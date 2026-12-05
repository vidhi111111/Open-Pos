from marshmallow import post_load, validate
from src import BaseSchema, ma
from .models import Company


class CompanySchema(BaseSchema):
    class Meta:
        model = Company
        exclude = ('creator', 'users')

    id = ma.String(dump_only=True)
    name = ma.String(required=True, validate=validate.Length(min=2, max=120))
    code = ma.String(validate=validate.Length(min=2, max=50))
    address = ma.String(required=True, validate=validate.Length(min=2))
    is_active = ma.Boolean()
    created_by = ma.String(dump_only=True)
    created_on = ma.DateTime(dump_only=True)
    updated_on = ma.DateTime(dump_only=True)
    admin = ma.Method('get_admin', dump_only=True)

    admin_name = ma.String(load_only=True, required=True, validate=validate.Length(min=2, max=55))
    admin_email = ma.Email(load_only=True, required=True)
    admin_mobile = ma.String(load_only=True, required=True, validate=validate.Length(min=7, max=20))
    admin_password = ma.String(load_only=True, required=True, validate=validate.Length(min=6, max=128))

    def get_admin(self, obj):
        from src.user.models import Role, User
        if not obj or not getattr(obj, 'id', None):
            return None
        admin_user = (
            User.query.join(User.roles)
            .filter(User.company_id == obj.id, Role.name == 'company_admin')
            .order_by(User.created_on.asc())
            .first()
        )
        if not admin_user:
            return None
        return {
            'id': admin_user.id,
            'name': admin_user.name,
            'email': admin_user.email,
            'mobile_number': admin_user.mobile_number,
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
