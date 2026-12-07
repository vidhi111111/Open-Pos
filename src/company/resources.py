from datetime import datetime
from flask import request
from flask_security import current_user
from sqlalchemy import false, or_

from src.utils import ModelResource, db, operators as ops
from .models import Company
from .schemas import CompanySchema
from .task import attach_company_admin, generate_company_code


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

        search = (request.args.get('search') or '').strip()
        if search:
            term = f'%{search}%'
            qs = qs.filter(
                or_(
                    Company.name.ilike(term),
                    Company.code.ilike(term),
                    Company.address.ilike(term),
                )
            )

        if '__order_by' not in request.args:
            qs = qs.order_by(Company.created_on.desc())
        return qs

    def has_change_permission(self, obj):
        return current_user.has_role('super_admin')

    def has_delete_permission(self, obj):
        return False

    def has_add_permission(self, objects):
        if not current_user.has_role('super_admin'):
            return False
        for company in objects:
            company.code = generate_company_code(company.name)
            company.created_by = current_user.id
        return True

    def after_object_save(self, objects):
        for company in objects:
            admin_data = getattr(company, '_admin_data', None)
            if admin_data:
                attach_company_admin(company, admin_data, created_by=current_user.id)
        db.session.flush()

    def after_object_update(self, obj):
        obj.updated_on = datetime.utcnow()
        db.session.flush()
