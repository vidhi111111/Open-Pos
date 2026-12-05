from src import BaseSchema, ma
from .models import AuditLog


class AuditLogSchema(BaseSchema):
    class Meta:
        model = AuditLog
        exclude = ('updated_on',)

    id = ma.String(dump_only=True)
    actor_id = ma.String(dump_only=True)
    actor_name = ma.String(dump_only=True)
    actor_email = ma.String(dump_only=True)
    actor_role = ma.String(dump_only=True)
    level = ma.String(dump_only=True)
    company_id = ma.String(dump_only=True)
    store_id = ma.String(dump_only=True)
    module = ma.String(dump_only=True)
    action = ma.String(dump_only=True)
    entity_id = ma.String(dump_only=True)
    http_method = ma.String(dump_only=True)
    endpoint = ma.String(dump_only=True)
    outcome = ma.String(dump_only=True)
    failure_stage = ma.String(dump_only=True)
    http_status = ma.Integer(dump_only=True)
    message = ma.String(dump_only=True)
    payload = ma.Raw(dump_only=True)
    created_on = ma.DateTime(dump_only=True)
