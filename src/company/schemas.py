from marshmallow import post_load, validate
from src import BaseSchema, ma
from src.utils.schema import unique_value
from .models import Company

class CompanySchema(BaseSchema):
    class Meta:
        model = Company
        exclude = ('creator', 'users')
        strip_fields = ('name', 'address')

    id = ma.String(dump_only=True)
    name = ma.String(
        required=True,
        validate=[validate.Length(min=2, max=120), unique_value(Company, 'name', 'Company name', lower=True)],
    )
    code = ma.String(dump_only=True)
    address = ma.String(required=True, validate=validate.Length(min=2))
    is_active = ma.Boolean()
    created_by = ma.String(dump_only=True)
    created_on = ma.DateTime(dump_only=True)
    updated_on = ma.DateTime(dump_only=True)
    admin = ma.Nested(
        'UserSchema',
        only=('id', 'name', 'email', 'mobile_number', 'raw_password'),
        required=True,
    )

    @post_load
    def make_instance(self, data):
        admin_user = data.pop('admin', None)
        company = super(CompanySchema, self).make_instance(data)
        if admin_user:
            company._admin_user = admin_user
        return company
