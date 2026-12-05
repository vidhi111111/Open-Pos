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


if __name__ == '__main__':
    unittest.main()
