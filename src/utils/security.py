from functools import wraps
from flask import current_app, g, jsonify, make_response, request, session
from flask_principal import Identity, identity_changed
from flask_security import Security, SQLAlchemyUserDatastore, current_user
from flask_security.utils import verify_hash
from sqlalchemy import false


def scope_query_by_company(qs, model_cls, company_col='company_id'):
    if not current_user.company_id:
        return qs.filter(false())
    return qs.filter(getattr(model_cls, company_col) == current_user.company_id)


def _log_auth_block(message, http_status):
    from src.audit import record_log
    parts = request.path.strip('/').split('/')
    module = parts[2] if len(parts) > 2 else 'auth'
    record_log(
        module=module,
        action=f"{request.method}_{module.upper()}",
        outcome='FAILED',
        http_status=http_status,
        message=message,
        failure_stage='AUTH_OR_PERMISSION',
    )


def active_tenant_required(fn):
    @wraps(fn)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated:
            return make_response(jsonify({'error': True, 'message': 'Unauthorized: Invalid or missing token'}), 401)
        if not current_user.active:
            msg = 'User account is inactive'
            _log_auth_block(msg, 403)
            return make_response(jsonify({'error': True, 'message': msg}), 403)
        if current_user.company_id and (not current_user.company or not current_user.company.is_active):
            msg = 'Company is inactive'
            _log_auth_block(msg, 403)
            return make_response(jsonify({'error': True, 'message': msg}), 403)
        return fn(*args, **kwargs)
    return decorated


def permission_required(perm_name):
    def decorator(fn):
        @wraps(fn)
        def decorated(*args, **kwargs):
            if not current_user.is_authenticated:
                return make_response(jsonify({'error': True, 'message': 'Unauthorized: Invalid or missing token'}), 401)
            if not current_user.has_permission(perm_name):
                msg = f"Forbidden: Missing permission '{perm_name}'"
                _log_auth_block(msg, 403)
                return make_response(jsonify({'error': True, 'message': msg}), 403)
            return fn(*args, **kwargs)
        return decorated
    return decorator


class AppSecurity(Security):
    def init_app(self, app, datastore=None, **kwargs):
        from src.user import models
        global user_data_store
        user_data_store = datastore or SQLAlchemyUserDatastore(models.db, models.User, models.Role)
        state = super().init_app(app, datastore=user_data_store, **kwargs)

        @app.before_request
        def prioritize_header_token():
            if request.headers.get(state.token_authentication_header):
                session.pop('_user_id', None)
                session.pop('user_id', None)

        @state.unauthorized_handler
        def unauthorized_callback():
            if current_user.is_authenticated:
                msg = 'Forbidden: Insufficient permissions'
                _log_auth_block(msg, 403)
                return make_response(jsonify({'error': True, 'message': msg}), 403)
            return make_response(jsonify({'error': True, 'message': 'Unauthorized: Invalid or missing token'}), 401)

        @state.login_manager.request_loader
        def load_user_from_request(req):
            token = req.headers.get(state.token_authentication_header)
            if token and token.lower().startswith('bearer '):
                token = token[7:].strip()
            if not token:
                token = req.cookies.get('auth_token')
            if token:
                try:
                    data = state.remember_token_serializer.loads(token, max_age=state.token_max_age)
                    user = state.datastore.find_user(id=data[0])
                    if user and verify_hash(data[1], user.password):
                        g._login_user = user
                        identity_changed.send(current_app._get_current_object(), identity=Identity(user.id))
                        return user
                except Exception:
                    pass
            return state.login_manager.anonymous_user()

        return state


user_data_store = None
security = AppSecurity()
