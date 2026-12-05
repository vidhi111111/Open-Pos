from datetime import datetime
from flask_security import current_user
from flask_security.utils import encrypt_password
from sqlalchemy import false, or_

from src.utils import AssociationModelResource, ModelResource, db, operators as ops
from .schemas import (
    Permission, PermissionSchema, Role, RoleSchema,
    User, UserRole, UserRoleSchema, UserSchema,
)


class UserResource(ModelResource):
    model = User
    schema = UserSchema

    auth_required = True
    roles_accepted = ('super_admin', 'company_admin')

    optional = (
        'current_login_at', 'current_login_ip',
        'last_login_at', 'last_login_ip', 'login_count', 'confirmed_at',
    )

    filters = {
        'name': [ops.Equal, ops.Contains],
        'email': [ops.Equal, ops.Contains],
        'active': [ops.Boolean],
        'id': [ops.Equal],
    }

    order_by = ['email', 'id', 'name', 'created_on']

    def has_read_permission(self, qs):
        if current_user.has_role('super_admin'):
            return qs.filter(User.company_id.is_(None))
        if current_user.company_id:
            if current_user.has_role('company_admin'):
                return qs.filter(User.company_id == current_user.company_id)
            return qs.filter(User.id == current_user.id, User.company_id == current_user.company_id)
        return qs.filter(false())

    def has_change_permission(self, obj):
        if current_user.has_role('company_admin') and current_user.company_id:
            return obj.company_id == current_user.company_id
        return False

    def has_delete_permission(self, obj):
        return False

    def has_add_permission(self, objects):
        return bool(current_user.has_role('company_admin') and current_user.company_id)

    def before_object_save(self, data):
        normalized = []
        for raw in data:
            item = dict(raw or {})
            if 'password' in item and 'raw_password' not in item:
                item['raw_password'] = item.pop('password')
            if isinstance(item.get('name'), str):
                item['name'] = item['name'].strip()
            if isinstance(item.get('email'), str):
                item['email'] = item['email'].strip().lower()
            if isinstance(item.get('mobile_number'), str):
                item['mobile_number'] = item['mobile_number'].strip()
            normalized.append(item)
        return normalized

    def after_object_save(self, objects):
        for obj in objects:
            obj.company_id = current_user.company_id
            obj.created_by = current_user.id
            obj.confirmed_at = obj.confirmed_at or datetime.utcnow()
            raw_pwd = getattr(obj, '_raw_password', None) or 'Password@123'
            obj.password = encrypt_password(raw_pwd)
        db.session.flush()

    def before_object_update(self, data, obj=None):
        cleaned = dict(data or {})
        for readonly_key in ('id', 'company_id', 'created_by', 'created_on', 'updated_on', 'password'):
            cleaned.pop(readonly_key, None)
        if isinstance(cleaned.get('name'), str):
            cleaned['name'] = cleaned['name'].strip()
        if isinstance(cleaned.get('email'), str):
            cleaned['email'] = cleaned['email'].strip().lower()
        if isinstance(cleaned.get('mobile_number'), str):
            cleaned['mobile_number'] = cleaned['mobile_number'].strip()
        return cleaned

    def after_object_update(self, obj):
        obj.updated_on = datetime.utcnow()
        db.session.flush()


class PermissionResource(ModelResource):
    model = Permission
    schema = PermissionSchema
    auth_required = True

    filters = {
        'name': [ops.Equal, ops.Contains],
        'module': [ops.Equal, ops.In],
        'level': [ops.Equal],
    }

    order_by = ['module', 'name', 'id']

    def has_read_permission(self, qs):
        if current_user.has_role('super_admin'):
            return qs
        if current_user.company_id:
            return qs.filter(Permission.level == 'COMPANY')
        return qs.filter(false())

    def has_change_permission(self, obj):
        return False

    def has_delete_permission(self, obj):
        return False

    def has_add_permission(self, objects):
        return False


class RoleResource(ModelResource):
    model = Role
    schema = RoleSchema
    auth_required = True

    filters = {
        'name': [ops.Equal, ops.Contains],
        'scope': [ops.Equal],
        'is_system': [ops.Boolean],
        'id': [ops.Equal],
    }

    order_by = ['name', 'scope', 'id']

    def has_read_permission(self, qs):
        if current_user.has_role('super_admin'):
            return qs.filter(Role.name == 'super_admin')
        if current_user.company_id:
            return qs.filter(
                or_(
                    Role.company_id == current_user.company_id,
                    (Role.company_id.is_(None) & (Role.name == 'company_admin')),
                )
            )
        return qs.filter(false())

    def has_change_permission(self, obj):
        return False

    def has_delete_permission(self, obj):
        return False

    def has_add_permission(self, objects):
        return False


class UserRoleResource(AssociationModelResource):
    model = UserRole
    schema = UserRoleSchema

    auth_required = True
    roles_accepted = ('super_admin', 'company_admin')

    def has_read_permission(self, qs):
        if current_user.company_id:
            return qs.join(User, UserRole.user_id == User.id).filter(User.company_id == current_user.company_id)
        return qs

    def _same_company(self, data):
        if current_user.has_role('company_admin') and current_user.company_id:
            target_company = User.query.with_entities(User.company_id).filter(User.id == data.get('user_id')).scalar()
            return target_company == current_user.company_id
        return False

    def has_change_permission(self, obj, data):
        return self._same_company(data)

    def has_delete_permission(self, obj, data):
        return self._same_company(data)

    def has_add_permission(self, obj, data):
        return self._same_company(data)
