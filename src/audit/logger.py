from flask import has_request_context, request
from flask_security import current_user
from src.utils import db
from .models import AuditLog

SENSITIVE_KEYS = ('password', 'secret', 'token')


def sanitize_payload(data):
    if isinstance(data, dict):
        cleaned = {}
        for k, v in data.items():
            if any(s in str(k).lower() for s in SENSITIVE_KEYS):
                cleaned[k] = '***'
            else:
                cleaned[k] = sanitize_payload(v)
        return cleaned
    if isinstance(data, list):
        return [sanitize_payload(item) for item in data]
    return data


def record_log(
    module,
    action,
    outcome,
    http_status,
    message,
    failure_stage='NONE',
    entity_id=None,
    payload=None,
    level=None,
    company_id=None,
    store_id=None,
    actor=None,
):
    try:
        user = actor
        if user is None and has_request_context() and getattr(current_user, 'is_authenticated', False):
            user = current_user

        actor_id = getattr(user, 'id', None) if user else None
        actor_name = getattr(user, 'name', None) if user else None
        actor_email = getattr(user, 'email', None) if user else None
        actor_role = user.roles[0].name if (user and getattr(user, 'roles', None)) else None

        resolved_company_id = company_id if company_id is not None else (getattr(user, 'company_id', None) if user else None)
        if level is None:
            resolved_level = 'PLATFORM' if (actor_role == 'super_admin' or resolved_company_id is None) else 'COMPANY'
        else:
            resolved_level = level

        http_method = request.method if has_request_context() else None
        endpoint = request.path if has_request_context() else None

        if payload is None and has_request_context() and http_method in ('POST', 'PUT', 'PATCH'):
            raw_json = request.get_json(silent=True)
            if raw_json is not None:
                payload = raw_json

        log_entry = AuditLog(
            actor_id=actor_id,
            actor_name=actor_name,
            actor_email=actor_email,
            actor_role=actor_role,
            level=resolved_level,
            company_id=resolved_company_id,
            store_id=store_id,
            module=module,
            action=action,
            entity_id=str(entity_id) if entity_id else None,
            http_method=http_method,
            endpoint=endpoint,
            outcome=outcome,
            failure_stage=failure_stage if outcome == 'FAILED' else 'NONE',
            http_status=http_status,
            message=str(message),
            payload=sanitize_payload(payload) if payload is not None else None,
        )
        db.session.add(log_entry)
        db.session.commit()
        return log_entry
    except Exception:
        db.session.rollback()
        return None
