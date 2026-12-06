from flask import request
from flask_security import current_user
from sqlalchemy import false, or_
from src.utils import ModelResource, operators as ops
from src.utils.security import get_current_company_id, scope_query_by_company
from .models import AuditLog
from .schemas import AuditLogSchema


class AuditLogResource(ModelResource):
    model = AuditLog
    schema = AuditLogSchema
    auth_required = True

    filters = {
        'module': [ops.Equal, ops.In],
        'action': [ops.Equal, ops.Contains, ops.In],
        'outcome': [ops.Equal],
        'failure_stage': [ops.Equal, ops.In],
        'actor_id': [ops.Equal],
        'store_id': [ops.Equal, ops.In],
        'http_status': [ops.Equal],
        'id': [ops.Equal],
    }

    order_by = ['created_on', 'http_status', 'module', 'action', 'outcome']

    def has_read_permission(self, qs):
        if current_user.has_role('super_admin'):
            scoped = qs.filter(AuditLog.level == 'PLATFORM')
        elif get_current_company_id():
            scoped = scope_query_by_company(qs, AuditLog).filter(AuditLog.level == 'COMPANY')
            if not current_user.has_role('company_admin'):
                store_ids = getattr(current_user, 'store_ids', None)
                if store_ids:
                    scoped = scoped.filter(
                        or_(AuditLog.store_id.in_(store_ids), AuditLog.actor_id == current_user.id),
                    )
                else:
                    scoped = scoped.filter(AuditLog.actor_id == current_user.id)
        else:
            return qs.filter(false())

        if '__order_by' not in request.args:
            scoped = scoped.order_by(AuditLog.created_on.desc())
        return scoped

    def has_change_permission(self, obj):
        return False

    def has_delete_permission(self, obj):
        return False

    def has_add_permission(self, objects):
        return False
