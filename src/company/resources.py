from flask_security import current_user
from sqlalchemy import false
from src.utils import ModelResource, operators as ops
from .models import Company
from .schemas import CompanySchema
from .task import create_company_admin, generate_company_code

class CompanyResource(ModelResource):
    model = Company
    schema = CompanySchema

    auth_required = True
    roles_accepted = ('super_admin',)

    filters = {
        'name': [ops.Equal, ops.Contains],
        'code': [ops.Equal, ops.Contains],
        'is_active': [ops.Boolean],
        'id': [ops.Equal],
    }

    order_by = ['name', 'code', 'is_active', 'created_on', 'updated_on', 'id']

    def has_read_permission(self, qs):
        return qs if current_user.has_role('super_admin') else qs.filter(false())

    def has_change_permission(self, obj):
        return current_user.has_role('super_admin')

    def has_delete_permission(self, obj):
        return False

    def has_add_permission(self, objects):
        if not current_user.has_role('super_admin'):
            return False
        for company in objects:
            company.code = generate_company_code(company.name)
        return True

    def after_object_save(self, objects):
        for company in objects:
            admin_user = getattr(company, '_admin_user', None)
            if admin_user:
                create_company_admin(company.id, admin_user, created_by=current_user.id)