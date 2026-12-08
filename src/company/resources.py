from flask import request
from flask_security import current_user
from sqlalchemy import false, or_

from src.utils import ModelResource, db, operators as ops
from .models import Company
from .schemas import CompanySchema
from .task import CompanyTask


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
        if not current_user.has_role('super_admin'):
            return qs.filter(false())

        return qs

    def has_change_permission(self, obj):
        return current_user.has_role('super_admin')

    def has_delete_permission(self, obj):
        return False

    def before_object_save(self, data):
        for item in data:
            if isinstance(item, dict):
                item['code'] = generate_company_code(item.get('name'))
        return data

    def before_object_update(self, data, obj=None):
        return data

    def has_add_permission(self, objects):
        if not current_user.has_role('super_admin'):
            return False
        for company in objects:
            company.code = CompanyTask.generate_code(company.name)
        return True

    def after_object_save(self, objects):
        for company in objects:
            admin_data = getattr(company, '_admin_data', None)
            if admin_data:
                CompanyTask.create_company_admin(company.id, admin_data, created_by=current_user.id)
        db.session.flush()