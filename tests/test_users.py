import os
import unittest
from datetime import datetime

os.environ['PYTH_SRVR'] = 'testing'
os.environ['TEST_DATABASE_URI'] = 'sqlite:///:memory:'

from flask_security.utils import encrypt_password
from manager import app, db
from src.company.models import Company
from src.user.models import Role, User
from src.user.task import seed_rbac


class CompanyOnboardingTestCase(unittest.TestCase):

    def setUp(self):
        self.ctx = app.app_context()
        self.ctx.push()
        db.create_all()
        seed_rbac()

        super_role = Role.query.filter_by(name='super_admin', company_id=None).first()
        self.super_admin = User(
            email='superadmin@jeebly.com',
            name='Tariq Al Mansoori',
            mobile_number='971509000001',
            password=encrypt_password('Password@123'),
            active=True,
            confirmed_at=datetime.utcnow(),
        )
        self.super_admin.roles.append(super_role)
        db.session.add(self.super_admin)
        db.session.commit()

        self.client = app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def _login(self, email, password='Password@123'):
        res = self.client.post('/api/v1/login', json={'email': email, 'password': password})
        return res, res.get_json()

    def test_super_admin_creates_company_and_single_initial_admin(self):
        res, body = self._login('superadmin@jeebly.com')
        self.assertEqual(res.status_code, 200)
        token = body['authentication_token']

        create_res = self.client.post(
            '/api/v1/companies',
            headers={'Authorization': token},
            json={
                'name': '  Al Noor Fresh Mart LLC  ',
                'address': '  Marina Plaza, Dubai Marina  ',
                'admin_name': 'Priya Sharma',
                'admin_email': 'PRIYA@alnoormart.ae',
                'admin_mobile': '971504111001',
                'admin_password': 'Password@123',
            },
        )
        self.assertEqual(create_res.status_code, 201)
        payload = create_res.get_json()
        self.assertTrue(payload['success'])
        created = payload['data'][0]
        self.assertEqual(created['name'], 'Al Noor Fresh Mart LLC')
        self.assertEqual(created['address'], 'Marina Plaza, Dubai Marina')
        self.assertTrue(created['is_active'])
        self.assertIsNotNone(created['admin'])
        self.assertEqual(created['admin']['email'], 'priya@alnoormart.ae')

        company = Company.query.get(created['id'])
        self.assertIsNotNone(company)
        company_users = User.query.filter_by(company_id=company.id).all()
        self.assertEqual(len(company_users), 1)
        self.assertEqual(company_users[0].roles[0].name, 'company_admin')

    def test_failed_admin_creation_rolls_back_company(self):
        _, body = self._login('superadmin@jeebly.com')
        token = body['authentication_token']

        dup_res = self.client.post(
            '/api/v1/companies',
            headers={'Authorization': token},
            json={
                'name': 'Rollback Test Corp',
                'address': 'Business Bay, Dubai',
                'admin_name': 'Duplicate Admin',
                'admin_email': 'superadmin@jeebly.com',
                'admin_mobile': '971509998877',
                'admin_password': 'Password@123',
            },
        )
        self.assertEqual(dup_res.status_code, 400)
        self.assertEqual(Company.query.filter_by(name='Rollback Test Corp').count(), 0)

        dup_mobile_res = self.client.post(
            '/api/v1/companies',
            headers={'Authorization': token},
            json={
                'name': 'Rollback Mobile Corp',
                'address': 'JLT, Dubai',
                'admin_name': 'Mobile Clash',
                'admin_email': 'unique@rollback.ae',
                'admin_mobile': '971509000001',
                'admin_password': 'Password@123',
            },
        )
        self.assertEqual(dup_mobile_res.status_code, 400)
        self.assertEqual(Company.query.filter_by(name='Rollback Mobile Corp').count(), 0)

    def test_list_update_status_and_rbac_blocking(self):
        _, body = self._login('superadmin@jeebly.com')
        super_token = body['authentication_token']

        create_res = self.client.post(
            '/api/v1/companies',
            headers={'Authorization': super_token},
            json={
                'name': 'Oasis Gourmet Kitchens',
                'address': 'Bay Square 7, Dubai',
                'admin_name': 'Omar Al Falasi',
                'admin_email': 'omar@oasisgourmet.ae',
                'admin_mobile': '971526101001',
                'admin_password': 'Password@123',
            },
        )
        self.assertEqual(create_res.status_code, 201)
        company_id = create_res.get_json()['data'][0]['id']

        ca_res, ca_body = self._login('omar@oasisgourmet.ae')
        self.assertEqual(ca_res.status_code, 200)
        ca_token = ca_body['authentication_token']

        forbidden_res = self.client.post(
            '/api/v1/companies',
            headers={'Authorization': ca_token},
            json={
                'name': 'Unauthorized Co',
                'address': 'Sharjah',
                'admin_name': 'Test',
                'admin_email': 't@unauth.ae',
                'admin_mobile': '971501234567',
                'admin_password': 'Password@123',
            },
        )
        self.assertEqual(forbidden_res.status_code, 403)

        upd_res = self.client.put(
            f'/api/v1/companies/{company_id}',
            headers={'Authorization': super_token},
            json={'name': 'Oasis Gourmet Group', 'address': 'DIFC Gate 5, Dubai'},
        )
        self.assertEqual(upd_res.status_code, 200)
        self.assertEqual(upd_res.get_json()['data']['name'], 'Oasis Gourmet Group')

        toggle_res = self.client.put(
            f'/api/v1/companies/{company_id}',
            headers={'Authorization': super_token},
            json={'is_active': False},
        )
        self.assertEqual(toggle_res.status_code, 200)
        self.assertFalse(toggle_res.get_json()['data']['is_active'])

        blocked_login, _ = self._login('omar@oasisgourmet.ae')
        self.assertEqual(blocked_login.status_code, 403)

        stats_res = self.client.get('/api/v1/companies/stats', headers={'Authorization': super_token})
        self.assertEqual(stats_res.status_code, 200)
        stats = stats_res.get_json()['data']
        self.assertEqual(stats['total'], 1)
        self.assertEqual(stats['inactive'], 1)

    def test_tenant_isolation_company_a_cannot_access_company_b(self):
        _, super_body = self._login('superadmin@jeebly.com')
        super_token = super_body['authentication_token']

        res_a = self.client.post(
            '/api/v1/companies',
            headers={'Authorization': super_token},
            json={
                'name': 'Company Alpha LLC',
                'address': 'Dubai Marina',
                'admin_name': 'Admin Alpha',
                'admin_email': 'admin@alpha.ae',
                'admin_mobile': '971501110001',
                'admin_password': 'Password@123',
            },
        )
        self.assertEqual(res_a.status_code, 201)
        company_a = res_a.get_json()['data'][0]

        res_b = self.client.post(
            '/api/v1/companies',
            headers={'Authorization': super_token},
            json={
                'name': 'Company Beta LLC',
                'address': 'Abu Dhabi',
                'admin_name': 'Admin Beta',
                'admin_email': 'admin@beta.ae',
                'admin_mobile': '971502220001',
                'admin_password': 'Password@123',
            },
        )
        self.assertEqual(res_b.status_code, 201)
        company_b = res_b.get_json()['data'][0]
        beta_admin_id = company_b['admin']['id']

        _, alpha_body = self._login('admin@alpha.ae')
        alpha_token = alpha_body['authentication_token']

        # Company A admin creates a user while attempting to spoof company_id = company_b.id
        create_user_res = self.client.post(
            '/api/v1/user',
            headers={'Authorization': alpha_token},
            json={
                'name': 'Alpha Staff',
                'email': 'staff@alpha.ae',
                'mobile_number': '971501110002',
                'password': 'Password@123',
                'company_id': company_b['id'],
            },
        )
        self.assertEqual(create_user_res.status_code, 201)
        created_staff = create_user_res.get_json()['data'][0]
        self.assertEqual(created_staff['company_id'], company_a['id'])

        # Company A listing users only returns Company A users (never Beta)
        list_res = self.client.get('/api/v1/user', headers={'Authorization': alpha_token})
        self.assertEqual(list_res.status_code, 200)
        listed_ids = [u['id'] for u in list_res.get_json()['data']]
        self.assertNotIn(beta_admin_id, listed_ids)
        self.assertIn(created_staff['id'], listed_ids)

        # Direct GET on Company B user is blocked (404/403)
        read_beta_res = self.client.get(f'/api/v1/user/{beta_admin_id}', headers={'Authorization': alpha_token})
        self.assertIn(read_beta_res.status_code, (403, 404))

        # Direct PUT on Company B user is blocked and leaves Beta admin untouched
        mod_beta_res = self.client.put(
            f'/api/v1/user/{beta_admin_id}',
            headers={'Authorization': alpha_token},
            json={'name': 'Hacked Beta'},
        )
        self.assertIn(mod_beta_res.status_code, (403, 404))
        beta_user_db = User.query.get(beta_admin_id)
        self.assertEqual(beta_user_db.name, 'Admin Beta')

        # Direct GET/PUT on Company B resource is blocked (403)
        comp_b_get = self.client.get(f"/api/v1/companies/{company_b['id']}", headers={'Authorization': alpha_token})
        self.assertEqual(comp_b_get.status_code, 403)
        comp_b_put = self.client.put(
            f"/api/v1/companies/{company_b['id']}",
            headers={'Authorization': alpha_token},
            json={'name': 'Hacked Co'},
        )
        self.assertEqual(comp_b_put.status_code, 403)

        # /me returns Company A context
        me_res = self.client.get('/api/v1/me', headers={'Authorization': alpha_token})
        self.assertEqual(me_res.status_code, 200)
        self.assertEqual(me_res.get_json()['data']['company_id'], company_a['id'])

    def test_day6_active_inactive_invalid_login_and_me_protection(self):
        # Unauthenticated access to protected endpoints returns 401
        self.assertEqual(self.client.get('/api/v1/me').status_code, 401)
        self.assertEqual(self.client.get('/api/v1/companies').status_code, 401)

        # Invalid credentials are blocked (403)
        bad_res, _ = self._login('superadmin@jeebly.com', 'WrongPassword')
        self.assertEqual(bad_res.status_code, 403)

        # Active user logs in and /me exposes active status
        ok_res, ok_body = self._login('superadmin@jeebly.com')
        self.assertEqual(ok_res.status_code, 200)
        token = ok_body['authentication_token']

        me_res = self.client.get('/api/v1/me', headers={'Authorization': token})
        self.assertEqual(me_res.status_code, 200)
        me_data = me_res.get_json()['data']
        self.assertTrue(me_data['active'])
        self.assertTrue(me_data['is_active'])

        # Deactivate user -> blocked on both /me and /login
        self.super_admin.active = False
        db.session.commit()

        me_blocked = self.client.get('/api/v1/me', headers={'Authorization': token})
        self.assertIn(me_blocked.status_code, (401, 403))

        login_blocked, _ = self._login('superadmin@jeebly.com')
        self.assertEqual(login_blocked.status_code, 403)


if __name__ == '__main__':
    unittest.main()
