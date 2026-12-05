from datetime import datetime
from flask import request
from flask_security import current_user
from sqlalchemy import false, or_

from src.utils import ModelResource, db, operators as ops
from src.utils.exceptions import CustomException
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

        active_arg = (request.args.get('is_active') or request.args.get('status') or '').strip().lower()
        if active_arg in ('true', '1', 'active'):
            qs = qs.filter(Company.is_active.is_(True))
        elif active_arg in ('false', '0', 'inactive'):
            qs = qs.filter(Company.is_active.is_(False))

        if '__order_by' not in request.args:
            qs = qs.order_by(Company.created_on.desc())
        return qs

    def has_change_permission(self, obj):
        return current_user.has_role('super_admin')

    def has_delete_permission(self, obj):
        return False

    def has_add_permission(self, objects):
        return current_user.has_role('super_admin')

    def before_object_save(self, data):
        normalized = []
        for raw in data:
            item = dict(raw or {})
            nested_admin = item.pop('admin', None)
            if isinstance(nested_admin, dict):
                item.setdefault('admin_name', nested_admin.get('name'))
                item.setdefault('admin_email', nested_admin.get('email'))
                item.setdefault('admin_mobile', nested_admin.get('mobile_number') or nested_admin.get('mobile'))
                item.setdefault('admin_password', nested_admin.get('password'))

            if isinstance(item.get('name'), str):
                item['name'] = item['name'].strip()
            if isinstance(item.get('address'), str):
                item['address'] = item['address'].strip()
            if isinstance(item.get('admin_name'), str):
                item['admin_name'] = item['admin_name'].strip()
            if isinstance(item.get('admin_email'), str):
                item['admin_email'] = item['admin_email'].strip().lower()
            if isinstance(item.get('admin_mobile'), str):
                item['admin_mobile'] = item['admin_mobile'].strip()

            if 'status' in item and 'is_active' not in item:
                item['is_active'] = item.pop('status')
            active_val = item.get('is_active')
            if isinstance(active_val, str):
                item['is_active'] = active_val.strip().lower() not in ('false', '0', 'inactive')

            raw_code = (item.get('code') or '').strip() if isinstance(item.get('code'), str) else ''
            item['code'] = raw_code.upper() if raw_code else generate_company_code(item.get('name'))
            normalized.append(item)
        return normalized

    def after_object_save(self, objects):
        for company in objects:
            company.created_by = current_user.id
            admin_data = getattr(company, '_admin_data', None)
            if not admin_data:
                raise CustomException(
                    data={},
                    message='Initial Company Admin details are required',
                    operation='Creating Company',
                    status=400,
                )
            attach_company_admin(company, admin_data, created_by=current_user.id)
        db.session.flush()

    def before_object_update(self, data, obj=None):
        cleaned = dict(data or {})
        for readonly_key in (
            'id', 'code', 'created_by', 'created_on', 'updated_on',
            'admin', 'admin_name', 'admin_email', 'admin_mobile', 'admin_password'
        ):
            cleaned.pop(readonly_key, None)

        if isinstance(cleaned.get('name'), str):
            cleaned['name'] = cleaned['name'].strip()
        if isinstance(cleaned.get('address'), str):
            cleaned['address'] = cleaned['address'].strip()

        if 'status' in cleaned and 'is_active' not in cleaned:
            cleaned['is_active'] = cleaned.pop('status')
        if 'is_active' in cleaned and isinstance(cleaned['is_active'], str):
            cleaned['is_active'] = cleaned['is_active'].strip().lower() in ('true', '1', 'active')

        return cleaned

    def after_object_update(self, obj):
        obj.updated_on = datetime.utcnow()
        db.session.flush()
