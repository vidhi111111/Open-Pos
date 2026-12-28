from marshmallow import post_load, validate
from src import BaseSchema, ma
from src.utils.schema import MOBILE_VALIDATOR, unique_value
from .models import Permission, Role, RolePermission, User, UserRole


class UserSchema(BaseSchema):
    class Meta:
        model = User
        exclude = ('updated_on', 'password')
        strip_fields = ('name', 'mobile_number')
        lower_fields = ('email',)

    id = ma.String(dump_only=True)
    email = ma.Email(required=True, validate=unique_value(User, 'email', 'Email', lower=True))
    name = ma.String(required=True, validate=validate.Length(min=2, max=55))
    mobile_number = ma.String(
        required=True,
        validate=[MOBILE_VALIDATOR, unique_value(User, 'mobile_number', 'Mobile number')],
    )
    active = ma.Boolean()
    company_id = ma.String(dump_only=True)
    created_by = ma.String(dump_only=True)
    created_on = ma.DateTime(dump_only=True)
    raw_password = ma.String(load_only=True, required=True, validate=validate.Length(min=6, max=128))
    company = ma.Nested('CompanySchema', only=('id', 'name', 'code', 'address', 'is_active'), dump_only=True)
    roles = ma.Nested('RoleSchema', many=True, dump_only=True, only=('id', 'name', 'scope', 'is_system'))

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
