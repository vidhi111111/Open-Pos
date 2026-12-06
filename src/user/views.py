from datetime import datetime
from flask import jsonify, make_response, request
from flask_security import auth_token_required, current_user
from flask_security.utils import logout_user, verify_and_update_password

from src import AssociationView, BaseView, api, bp, db
from src.audit import record_log
from src.utils.methods import Create, Fetch, List, Update
from src.utils.security import active_tenant_required
from .models import User
from .resources import PermissionResource, RoleResource, UserResource, UserRoleResource


def build_user_context(user):
    role_obj = user.roles[0] if user.roles else None
    permissions = [p.name for p in role_obj.permissions] if role_obj else []
    if role_obj and role_obj.name == 'super_admin' and not permissions:
        permissions = ['view_dashboard', 'view_company', 'add_company', 'change_company', 'change_company_status', 'view_role', 'view_log']
    elif role_obj and role_obj.name == 'company_admin' and not permissions:
        permissions = [
            'view_dashboard', 'view_log', 'view_role', 'add_role', 'change_role',
            'view_user', 'add_user', 'change_user', 'change_user_status',
            'view_outlet', 'add_outlet', 'change_outlet', 'change_outlet_status',
            'view_rider', 'add_rider', 'change_rider', 'change_rider_status', 'map_rider_outlet',
        ]

    company_data = None
    if user.company_id and user.company:
        company_data = {
            'id': user.company.id,
            'name': user.company.name,
            'code': user.company.code,
            'address': user.company.address,
            'is_active': user.company.is_active,
        }

    return {
        'id': user.id,
        'name': user.name,
        'email': user.email,
        'mobile_number': user.mobile_number,
        'active': bool(user.active),
        'is_active': bool(user.active),
        'company_id': user.company_id,
        'company': company_data,
        'role': {
            'id': role_obj.id,
            'name': role_obj.name,
            'scope': role_obj.scope,
            'is_system': role_obj.is_system,
        } if role_obj else None,
        'permissions': permissions,
        'outlet_ids': list(getattr(user, 'outlet_ids', []) or []),
    }


@api.register()
class UserView(BaseView):
    api_methods = [List, Fetch, Create, Update]

    @classmethod
    def get_resource(cls):
        return UserResource


@api.register()
class RoleView(BaseView):
    api_methods = [List]

    @classmethod
    def get_resource(cls):
        return RoleResource


@api.register()
class PermissionView(BaseView):
    api_methods = [List]

    @classmethod
    def get_resource(cls):
        return PermissionResource


@api.register()
class UserRoleAssociationView(AssociationView):

    @classmethod
    def get_resource(cls):
        return UserRoleResource


@bp.route('/login', methods=['POST'])
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''
    if not email or not password:
        msg = 'Email and password are required'
        record_log('auth', 'LOGIN', 'FAILED', 400, msg, failure_stage='SCHEMA_VALIDATION', payload=data, level='PLATFORM')
        return make_response(jsonify({'error': True, 'message': msg}), 400)

    user = User.query.filter(User.email == email).first()
    target_level = 'COMPANY' if (user and user.company_id) else 'PLATFORM'
    target_company_id = user.company_id if user else None

    if not user or not verify_and_update_password(password, user):
        record_log(
            'auth', 'LOGIN', 'FAILED', 403,
            f"Failed login attempt for '{email}'",
            failure_stage='AUTH_OR_PERMISSION', payload=data,
            level=target_level, company_id=target_company_id, actor=user,
        )
        return make_response(jsonify({'error': True, 'message': 'Invalid email or password'}), 403)

    if not user.active:
        msg = f"Blocked login for inactive user '{user.email}'"
        record_log('auth', 'LOGIN', 'FAILED', 403, msg, failure_stage='BUSINESS_RULE', payload=data, level=target_level, company_id=target_company_id, actor=user)
        return make_response(jsonify({'error': True, 'message': 'User account is inactive'}), 403)

    if user.company_id and (not user.company or not user.company.is_active):
        msg = f"Blocked login for '{user.email}' because company is INACTIVE"
        record_log('auth', 'LOGIN', 'FAILED', 403, msg, failure_stage='BUSINESS_RULE', payload=data, level='COMPANY', company_id=user.company_id, actor=user)
        return make_response(jsonify({'error': True, 'message': 'Company is inactive'}), 403)

    user.last_login_at = user.current_login_at
    user.current_login_at = datetime.utcnow()
    user.login_count = (user.login_count or 0) + 1
    db.session.commit()

    token = user.get_auth_token()
    context = build_user_context(user)
    record_log(
        'auth', 'LOGIN', 'SUCCESS', 200,
        f"User '{user.email}' logged in successfully",
        entity_id=user.id, payload=data,
        level=target_level, company_id=target_company_id, actor=user,
    )
    resp = make_response(jsonify({
        'success': True,
        'id': user.id,
        'company_id': user.company_id,
        'authentication_token': token,
        'token': token,
        'user': context,
    }), 200)
    resp.set_cookie('auth_token', token, httponly=True, samesite='Lax')
    return resp


@bp.route('/me', methods=['GET'])
@auth_token_required
@active_tenant_required
def get_me():
    context = build_user_context(current_user)
    return make_response(jsonify({'success': True, 'data': context}), 200)


@bp.route('/logout', methods=['POST'])
def logout():
    logout_user()
    resp = make_response(jsonify({'success': True, 'message': 'Logged out successfully'}), 200)
    resp.delete_cookie('auth_token')
    return resp
