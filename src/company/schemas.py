from marshmallow import ValidationError, post_load, pre_load, validate, validates
from sqlalchemy import func

from src import BaseSchema, ma
from .models import Company


class CompanySchema(BaseSchema):
    class Meta:
        model = Company
        exclude = ('creator', 'users')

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
    admin_email = ma.Email(load_only=True, required=True)
    admin_mobile = ma.String(load_only=True, required=True, validate=validate.Length(min=7, max=20))
    admin_password = ma.String(load_only=True, required=True, validate=validate.Length(min=6, max=128))

    @pre_load
    def clean_input(self, data):
        if not isinstance(data, dict):
            return data
        cleaned = dict(data)
        nested_admin = cleaned.pop('admin', None)
        if isinstance(nested_admin, dict):
            cleaned.setdefault('admin_name', nested_admin.get('name'))
            cleaned.setdefault('admin_email', nested_admin.get('email'))
            cleaned.setdefault('admin_mobile', nested_admin.get('mobile_number') or nested_admin.get('mobile'))
            cleaned.setdefault('admin_password', nested_admin.get('password'))

        for key in ('name', 'address', 'admin_name', 'admin_mobile'):
            if isinstance(cleaned.get(key), str):
                cleaned[key] = cleaned[key].strip()
        if isinstance(cleaned.get('admin_email'), str):
            cleaned['admin_email'] = cleaned['admin_email'].strip().lower()

        if self.partial:
            for key in ('admin_name', 'admin_email', 'admin_mobile', 'admin_password'):
                cleaned.pop(key, None)
        return cleaned

    @validates('admin_email')
    def validate_admin_email(self, value):
        from src.user.models import User
        if User.query.filter(func.lower(User.email) == value.lower()).first():
            raise ValidationError(f"Admin email '{value}' is already registered")

    @validates('admin_mobile')
    def validate_admin_mobile(self, value):
        from src.user.models import User
        if User.query.filter(User.mobile_number == value).first():
            raise ValidationError(f"Admin mobile number '{value}' is already registered")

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
