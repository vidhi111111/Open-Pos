from marshmallow import post_load, pre_load, validate
from src import BaseSchema, ma
from .models import Permission, Role, RolePermission, User, UserRole


class UserSchema(BaseSchema):
    class Meta:
        model = User
        exclude = ('updated_on', 'password', 'company')

    id = ma.String(dump_only=True)
    email = ma.Email(required=True)
    name = ma.String(required=True, validate=validate.Length(min=2, max=55))
    mobile_number = ma.String(required=True, validate=validate.Length(min=7, max=20))
    active = ma.Boolean()
    company_id = ma.String(dump_only=True)
    created_by = ma.String(dump_only=True)
    created_on = ma.DateTime(dump_only=True)
    raw_password = ma.String(load_only=True, validate=validate.Length(min=6, max=128))
    roles = ma.Nested('RoleSchema', many=True, dump_only=True, only=('id', 'name', 'scope', 'is_system'))

    @pre_load
    def clean_input(self, data):
        if not isinstance(data, dict):
            return data
        cleaned = dict(data)
        cleaned.pop('company_id', None)
        if 'password' in cleaned and 'raw_password' not in cleaned:
            cleaned['raw_password'] = cleaned.pop('password')
        for key in ('name', 'mobile_number'):
            if isinstance(cleaned.get(key), str):
                cleaned[key] = cleaned[key].strip()
        if isinstance(cleaned.get('email'), str):
            cleaned['email'] = cleaned['email'].strip().lower()
        return cleaned

    @post_load
    def make_instance(self, data):
        pwd = data.pop('raw_password', None)
        user = super(UserSchema, self).make_instance(data)
        if pwd:
            user._raw_password = pwd
        return user


class RoleSchema(BaseSchema):
    class Meta:
        model = Role
        exclude = ('updated_on', 'created_on', 'users')

    id = ma.String(dump_only=True)
    name = ma.String(required=True)
    description = ma.String()
    company_id = ma.String(dump_only=True)
    is_system = ma.Boolean(dump_only=True)
    scope = ma.String()
    permissions = ma.Nested('PermissionSchema', many=True, dump_only=True)


class UserRoleSchema(BaseSchema):
    class Meta:
        model = UserRole
        exclude = ('created_on', 'updated_on')

    id = ma.String(dump_only=True)
    user_id = ma.String(required=True)
    role_id = ma.String(required=True)
    user = ma.Nested('UserSchema', many=False, dump_only=True)
    role = ma.Nested('RoleSchema', many=False, dump_only=True)


class RolePermissionSchema(BaseSchema):
    class Meta:
        model = RolePermission
        exclude = ('created_on', 'updated_on')

    id = ma.String(dump_only=True)
    role_id = ma.String(required=True)
    permission_id = ma.String(required=True)
    permission = ma.Nested('PermissionSchema', many=False, dump_only=True)


class PermissionSchema(BaseSchema):
    class Meta:
        model = Permission
        exclude = ('created_on', 'updated_on', 'roles')

    id = ma.String(dump_only=True)
    name = ma.String(required=True)
    description = ma.String(dump_only=True)
    module = ma.String(dump_only=True)
    action = ma.String(dump_only=True)
    level = ma.String(dump_only=True)
