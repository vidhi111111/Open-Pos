from flask import request
from flask_security import current_user
from sqlalchemy import false, or_
from src.utils import ModelResource, operators as ops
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
        elif current_user.company_id:
            if current_user.has_role('company_admin'):
                scoped = qs.filter(
                    AuditLog.level == 'COMPANY',
                    AuditLog.company_id == current_user.company_id,
                )
            else:
                store_ids = getattr(current_user, 'store_ids', None)
                if store_ids:
                    scoped = qs.filter(
                        AuditLog.level == 'COMPANY',
                        AuditLog.company_id == current_user.company_id,
                        or_(AuditLog.store_id.in_(store_ids), AuditLog.actor_id == current_user.id),
                    )
                else:
                    scoped = qs.filter(
                        AuditLog.level == 'COMPANY',
                        AuditLog.company_id == current_user.company_id,
                        AuditLog.actor_id == current_user.id,
                    )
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
