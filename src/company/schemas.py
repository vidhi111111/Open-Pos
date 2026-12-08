from marshmallow import post_load, validate

from src import BaseSchema, ma
from src.utils.schema import MOBILE_VALIDATOR, unique_value
from .models import Company


def _get_user_model():
    from src.user.models import User
    return User


class CompanySchema(BaseSchema):
    class Meta:
        model = Company
        exclude = ('creator', 'users')
        strip_fields = ('name', 'address', 'admin_name', 'admin_mobile')
       

    id = ma.String(dump_only=True)
    name = ma.String(required=True, validate=validate.Length(min=2, max=120))
    code = ma.String(dump_only=True)
    address = ma.String(required=True, validate=validate.Length(min=2))
    is_active = ma.Boolean()
    created_by = ma.String(dump_only=True)
    created_on = ma.DateTime(dump_only=True)
    updated_on = ma.DateTime(dump_only=True)
    admin = ma.Method('get_admin', dump_only=True)

    admin_name = ma.String(load_only=True, required=True, validate=validate.Length(min=2, max=55))
    admin_email = ma.Email(
        load_only=True,
        required=True,
        validate=unique_value(_get_user_model, 'email', 'Admin email', lower=True),
    )
    admin_mobile = ma.String(
        load_only=True,
        required=True,
        validate=[MOBILE_VALIDATOR, unique_value(_get_user_model, 'mobile_number', 'Admin mobile number')],
    )
    admin_password = ma.String(load_only=True, required=True, validate=validate.Length(min=6, max=128))

    def get_admin(self, obj):
        from src.user.models import Role, User
        if not obj or not getattr(obj, 'id', None):
            return None
        row = (
            User.query.with_entities(User.id, User.name, User.email, User.mobile_number)
            .join(User.roles)
            .filter(User.company_id == obj.id, Role.name == 'company_admin')
            .order_by(User.created_on.asc())
            .first()
        )
        if not row:
            return None
        return {
            'id': row.id,
            'name': row.name,
            'email': row.email,
            'mobile_number': row.mobile_number,
        }

    @post_load
    def make_instance(self, data):
        admin_data = {
            k: data.pop(k)
            for k in ('admin_name', 'admin_email', 'admin_mobile', 'admin_password')
            if k in data
        }
        company = super(CompanySchema, self).make_instance(data)
        if admin_data:
            company._admin_data = admin_data
        return company
