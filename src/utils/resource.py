from abc import ABC, abstractmethod
from datetime import datetime
from typing import List, Tuple, Type

from flask import g, request
from flask_security import current_user
from sqlalchemy.exc import IntegrityError, OperationalError

from .exceptions import CustomException, RequestNotAllowed, ResourceNotFound, SQLIntegrityError, SQlOperationalError
from .models import db


class ModelResource(ABC):
    model = None
    schema = None
    filters = {}
    max_limit: int = 100
    default_limit: int = 50
    exclude_related_resource: Tuple[str] = ()
    order_by: List[str] = []
    only: Tuple[str] = ()
    exclude: Tuple[str] = ()
    include: Tuple[str] = ()
    optional: Tuple[str] = ()
    page: int = 1
    auth_required: bool = False
    export: bool = False
    max_export_limit: int = 5000
    roles_accepted: Tuple[str] = ()
    roles_required: Tuple[str] = ()
    company_scoped: bool = False

    def __init__(self):
        only_param = request.args.getlist('__only')
        if only_param:
            self.obj_only = tuple(only_param[0].split(',')) if len(only_param) == 1 else tuple(only_param)
        else:
            self.obj_only = self.only

        self.obj_exclude = []
        excl_param = request.args.getlist('__exclude')
        if excl_param:
            self.obj_exclude = excl_param[0].split(',') if len(excl_param) == 1 else list(excl_param)

        self.obj_exclude.extend(list(self.exclude))
        self.obj_optional = list(self.optional)

        incl_param = request.args.getlist('__include')
        if incl_param:
            optionals = incl_param[0].split(',') if len(incl_param) == 1 else incl_param
            for item in optionals:
                if item in self.obj_optional:
                    self.obj_optional.remove(item)

        self.obj_exclude.extend(self.obj_optional)

        try:
            self.page = max(1, int(request.args.get('__page', 1)))
        except (TypeError, ValueError):
            self.page = 1

        try:
            req_limit = int(request.args.get('__limit', self.default_limit))
            self.limit = req_limit if 1 <= req_limit <= self.max_limit else self.default_limit
        except (TypeError, ValueError):
            self.limit = self.default_limit

    def apply_filters(self, queryset, **kwargs):
        for k, v in kwargs.items():
            parts = k.split('__')
            if len(parts) >= 3 and parts[0] == '' and parts[1] in self.filters:
                val = v if isinstance(v, list) else [v]
                for operator in self.filters[parts[1]]:
                    if operator.op == parts[2]:
                        queryset = operator().prepare_queryset(queryset, self.model, parts[1], val)

        if '__distinct_by' in request.args and hasattr(self.model, request.args['__distinct_by']):
            queryset = queryset.distinct(getattr(self.model, request.args['__distinct_by']))
        return queryset

    def apply_ordering(self, queryset, order_by):
        desc = order_by.startswith('-')
        clean_field = order_by.lstrip('-')
        if clean_field in self.order_by and hasattr(self.model, clean_field):
            col = getattr(self.model, clean_field)
            queryset = queryset.order_by(col.desc() if desc else col)
        return queryset

    def dump_object(self, obj, many=False):
        schema_inst = self.schema(
            exclude=tuple(self.obj_exclude),
            only=tuple(self.obj_only) or None
        )
        return schema_inst.dump(obj, many=many).data

    def save_resource(self):
        from src.audit import record_log
        mod = self.model.__name__.lower()
        act = f"CREATE_{self.model.__name__.upper()}"
        raw_json = request.get_json(silent=True)
        if raw_json is None:
            record_log(mod, act, 'FAILED', 400, 'Invalid or empty JSON payload', failure_stage='SCHEMA_VALIDATION')
            return {'error': True, 'message': 'Invalid or empty JSON payload'}, 400

        data = raw_json if isinstance(raw_json, list) else [raw_json]
        try:
            res_before = self.before_object_save(data)
            if res_before is not None:
                data = res_before
        except CustomException as exc:
            db.session.rollback()
            msg = exc.message.get('message', 'Validation error') if isinstance(exc.message, dict) else str(exc.message)
            record_log(mod, act, 'FAILED', exc.status, msg, failure_stage='BUSINESS_RULE')
            return {'error': True, 'message': msg}, exc.status

        objects, errors = self.schema().load(data, session=db.session, many=True)
        if errors:
            db.session.rollback()
            record_log(mod, act, 'FAILED', 400, str(errors), failure_stage='SCHEMA_VALIDATION')
            return {'error': True, 'message': errors}, 400

        if not self.has_add_permission(objects):
            db.session.rollback()
            record_log(mod, act, 'FAILED', 403, 'Forbidden Permission Denied To Add Resource', failure_stage='AUTH_OR_PERMISSION')
            return {'error': True, 'message': 'Forbidden Permission Denied To Add Resource'}, 403

        try:
            is_auth = getattr(current_user, 'is_authenticated', False)
            actor_id = getattr(current_user, 'id', None) if is_auth else None
            tenant_id = getattr(current_user, 'company_id', None) if is_auth else None
            for obj in objects:
                if actor_id and hasattr(obj, 'created_by') and not getattr(obj, 'created_by', None):
                    obj.created_by = actor_id
                if self.company_scoped and tenant_id and hasattr(obj, 'company_id'):
                    obj.company_id = tenant_id
            db.session.add_all(objects)
            db.session.flush()
            self.after_object_save(objects)
            db.session.commit()
        except CustomException as exc:
            db.session.rollback()
            msg = exc.message.get('message', 'Operation failed') if isinstance(exc.message, dict) else str(exc.message)
            record_log(mod, act, 'FAILED', exc.status, msg, failure_stage='BUSINESS_RULE')
            return {'error': True, 'message': msg}, exc.status
        except IntegrityError as exc:
            db.session.rollback()
            record_log(mod, act, 'FAILED', 400, 'Integrity Error (duplicate or invalid reference)', failure_stage='DATABASE')
            raise SQLIntegrityError(data=data, message='Duplicate or invalid record value', operation='Adding Resource', status=400)
        except OperationalError:
            db.session.rollback()
            record_log(mod, act, 'FAILED', 400, 'Operational Error while adding resource', failure_stage='DATABASE')
            raise SQlOperationalError(data=data, message='Operational Error', operation='Adding Resource', status=400)

        first_id = objects[0].id if len(objects) == 1 else None
        record_log(mod, act, 'SUCCESS', 201, f"{self.model.__name__} created successfully", entity_id=first_id)
        return {
            'success': True,
            'message': 'Resource added successfully',
            'data': self.dump_object(objects, many=True),
        }, 201

    def update_single_resource(self, obj):
        from src.audit import record_log
        mod = self.model.__name__.lower()
        act = f"UPDATE_{self.model.__name__.upper()}"
        if not obj or not self.has_change_permission(obj):
            record_log(mod, act, 'FAILED', 403, 'Forbidden Permission Denied To Change Resource', failure_stage='AUTH_OR_PERMISSION', entity_id=getattr(obj, 'id', None))
            return {'error': True, 'message': 'Forbidden Permission Denied To Change Resource'}, 403

        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            record_log(mod, act, 'FAILED', 400, 'Invalid JSON body', failure_stage='SCHEMA_VALIDATION', entity_id=obj.id)
            return {'error': True, 'message': 'Invalid JSON body'}, 400

        try:
            res_before = self.before_object_update(payload, obj)
            if res_before is not None:
                payload = res_before
        except CustomException as exc:
            db.session.rollback()
            msg = exc.message.get('message', 'Validation error') if isinstance(exc.message, dict) else str(exc.message)
            record_log(mod, act, 'FAILED', exc.status, msg, failure_stage='BUSINESS_RULE', entity_id=obj.id)
            return {'error': True, 'message': msg}, exc.status

        g._updating_instance_id = getattr(obj, 'id', None)
        try:
            obj, errors = self.schema(exclude=self.exclude_related_resource).load(payload, instance=obj, partial=True)
        finally:
            g._updating_instance_id = None
        if errors:
            db.session.rollback()
            record_log(mod, act, 'FAILED', 400, str(errors), failure_stage='SCHEMA_VALIDATION', entity_id=obj.id)
            return {'error': True, 'message': errors}, 400

        try:
            if hasattr(obj, 'updated_on'):
                obj.updated_on = datetime.utcnow()
            db.session.flush()
            self.after_object_update(obj)
            db.session.commit()
        except CustomException as exc:
            db.session.rollback()
            msg = exc.message.get('message', 'Update failed') if isinstance(exc.message, dict) else str(exc.message)
            record_log(mod, act, 'FAILED', exc.status, msg, failure_stage='BUSINESS_RULE', entity_id=obj.id)
            return {'error': True, 'message': msg}, exc.status
        except IntegrityError:
            db.session.rollback()
            record_log(mod, act, 'FAILED', 400, 'Integrity Error while updating resource', failure_stage='DATABASE', entity_id=obj.id)
            raise SQLIntegrityError(data={}, message='Duplicate or invalid record value', operation='Updating Resource', status=400)
        except OperationalError:
            db.session.rollback()
            record_log(mod, act, 'FAILED', 400, 'Operational Error while updating resource', failure_stage='DATABASE', entity_id=obj.id)
            raise SQlOperationalError(data={}, message='Operational Error', operation='Updating Resource', status=400)

        record_log(mod, act, 'SUCCESS', 200, f"{self.model.__name__} updated successfully", entity_id=obj.id)
        return {
            'success': True,
            'message': f'{self.model.__name__} updated successfully',
            'data': self.dump_object(obj, many=False),
        }, 200

    def patch_resource(self, obj):
        return self.update_single_resource(obj)

    def update_resource(self):
        from src.audit import record_log
        mod = self.model.__name__.lower()
        act = f"BULK_UPDATE_{self.model.__name__.upper()}"
        raw_json = request.get_json(silent=True) or []
        data = raw_json if isinstance(raw_json, list) else [raw_json]
        objects = []
        for item in data:
            obj = self.schema().get_instance(item)
            if not obj or not self.has_change_permission(obj):
                db.session.rollback()
                record_log(mod, act, 'FAILED', 403, 'Forbidden Permission Denied To Update Resource', failure_stage='AUTH_OR_PERMISSION', entity_id=getattr(obj, 'id', None))
                return {'error': True, 'message': 'Forbidden Permission Denied To Update Resource'}, 403

            res_before = self.before_object_update(item, obj)
            if res_before is not None:
                item = res_before

            obj, errors = self.schema(exclude=self.exclude_related_resource).load(item, instance=obj, partial=True)
            if errors:
                db.session.rollback()
                record_log(mod, act, 'FAILED', 400, str(errors), failure_stage='SCHEMA_VALIDATION')
                return {'error': True, 'message': errors}, 400
            objects.append(obj)

        try:
            db.session.flush()
            for obj in objects:
                self.after_object_update(obj)
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            record_log(mod, act, 'FAILED', 400, 'Integrity Error while updating resource', failure_stage='DATABASE')
            raise SQLIntegrityError(data=data, message='Integrity Error', operation='Updating Resource', status=400)
        except OperationalError:
            db.session.rollback()
            record_log(mod, act, 'FAILED', 400, 'Operational Error while updating resource', failure_stage='DATABASE')
            raise SQlOperationalError(data=data, message='Operational Error', operation='Updating Resource', status=400)

        record_log(mod, act, 'SUCCESS', 200, f"{len(objects)} {self.model.__name__} record(s) updated")
        return {
            'success': True,
            'message': 'Resource Updated successfully',
            'data': self.dump_object(objects, many=True),
        }, 200

    def delete_resource(self, obj, slug):
        from src.audit import record_log
        mod = self.model.__name__.lower()
        act = f"DELETE_{mod.upper()}"
        if not self.has_delete_permission(obj):
            record_log(mod, act, 'FAILED', 403, 'Forbidden Permission Denied To Delete Resource', failure_stage='AUTH_OR_PERMISSION', entity_id=slug)
            return {'error': True, 'message': 'Forbidden Permission Denied To Delete Resource'}, 403

        try:
            self.before_object_delete(obj)
            db.session.delete(obj)
            db.session.flush()
            self.after_object_delete(obj)
            db.session.commit()
        except (IntegrityError, OperationalError):
            db.session.rollback()
            record_log(mod, act, 'FAILED', 400, 'Database Error while deleting resource', failure_stage='DATABASE', entity_id=slug)
            return {'error': True, 'message': 'Unable to delete resource'}, 400

        record_log(mod, act, 'SUCCESS', 204, f"{self.model.__name__} deleted successfully", entity_id=slug)
        return {}, 204

    @abstractmethod
    def has_read_permission(self, qs) -> Type[db.Model]:
        return qs

    @abstractmethod
    def has_change_permission(self, obj) -> bool:
        return True

    @abstractmethod
    def has_delete_permission(self, obj) -> bool:
        return True

    @abstractmethod
    def has_add_permission(self, obj) -> bool:
        return True

    def before_object_save(self, data):
        return data

    def after_object_save(self, objects) -> None:
        pass

    def before_object_update(self, data, obj=None):
        return data

    def after_object_update(self, obj) -> None:
        pass

    def before_object_delete(self, obj) -> None:
        pass

    def after_object_delete(self, obj) -> None:
        pass


class AssociationModelResource(ABC):
    model = None
    schema = None
    filters = {}
    max_limit: int = 100
    default_limit: int = 50
    exclude_related_resource: Tuple[str] = ()
    order_by: List[str] = []
    only: Tuple[str] = ()
    exclude: Tuple[str] = ()
    include: Tuple[str] = ()
    optional: Tuple[str] = ()
    page: int = 1
    auth_required = False
    roles_accepted: Tuple[str] = ()
    roles_required: Tuple[str] = ()
    company_scoped: bool = False

    def __init__(self):
        only_param = request.args.getlist('__only')
        if only_param:
            self.obj_only = tuple(only_param[0].split(',')) if len(only_param) == 1 else tuple(only_param)
        else:
            self.obj_only = self.only

        self.obj_exclude = []
        excl_param = request.args.getlist('__exclude')
        if excl_param:
            self.obj_exclude = excl_param[0].split(',') if len(excl_param) == 1 else list(excl_param)

        self.obj_exclude.extend(list(self.exclude))
        self.obj_optional = list(self.optional)
        self.obj_exclude.extend(self.obj_optional)

        self.page = int(request.args.get('__page')) if request.args.get('__page') else 1
        self.limit = int(request.args.get('__limit')) if request.args.get('__limit') and int(
            request.args.get('__limit')) <= self.max_limit else self.default_limit

    def apply_filters(self, queryset, **kwargs):
        for k, v in kwargs.items():
            parts = k.split('__')
            if len(parts) >= 3 and parts[0] == '' and parts[1] in self.filters:
                val = v if isinstance(v, list) else [v]
                for operator in self.filters[parts[1]]:
                    if operator.op == parts[2]:
                        queryset = operator().prepare_queryset(queryset, self.model, parts[1], val)
        return queryset

    def apply_ordering(self, queryset, order_by):
        desc = order_by.startswith('-')
        clean_field = order_by.lstrip('-')
        if clean_field in self.order_by and hasattr(self.model, clean_field):
            col = getattr(self.model, clean_field)
            queryset = queryset.order_by(col.desc() if desc else col)
        return queryset

    def add_relation(self, data):
        obj, errors = self.schema().load(data, session=db.session)
        if errors:
            raise CustomException(data=data, message=str(errors), operation='adding relation')
        if not self.has_add_permission(obj, data):
            raise RequestNotAllowed(data=data, message='Forbidden', operation='adding relation', status=403)
        db.session.add(obj)
        try:
            db.session.commit()
        except (IntegrityError, OperationalError) as exc:
            db.session.rollback()
            raise SQLIntegrityError(data=data, message=str(exc), operation='adding relation', status=400)

    def update_relation(self, data):
        obj = self.model.query.get(data.get('id'))
        if not obj:
            raise ResourceNotFound(data=data, message='Object not Found', operation='Updating relation', status=404)
        obj, errors = self.schema().load(data, instance=obj, partial=True)
        if errors:
            raise CustomException(data=data, message=str(errors), operation='updating relation')
        if not self.has_change_permission(obj, data):
            raise RequestNotAllowed(data=data, message='Permission Denied', operation='updating relation', status=403)
        try:
            db.session.commit()
        except (IntegrityError, OperationalError) as exc:
            db.session.rollback()
            raise SQLIntegrityError(data=data, message=str(exc), operation='updating relation', status=400)

    def remove_relation(self, data):
        query = self.model.query
        for k, v in data.items():
            if hasattr(self.model, k):
                query = query.filter(getattr(self.model, k) == v)
        obj = query.first()
        if not obj:
            raise ResourceNotFound(data=data, message='Object not Found', operation='deleting relation', status=404)
        if not self.has_delete_permission(obj, data):
            raise RequestNotAllowed(data=data, message='Permission Denied', operation='deleting relation', status=403)
        db.session.delete(obj)
        try:
            db.session.commit()
        except (IntegrityError, OperationalError) as exc:
            db.session.rollback()
            raise SQLIntegrityError(data=data, message=str(exc), operation='deleting relation', status=400)

    @abstractmethod
    def has_read_permission(self, qs):
        return qs

    @abstractmethod
    def has_change_permission(self, obj, data) -> bool:
        return True

    @abstractmethod
    def has_delete_permission(self, obj, data) -> bool:
        return True

    @abstractmethod
    def has_add_permission(self, obj, data) -> bool:
        return True


class CommonResource(ModelResource):
    auth_required = True
    roles_accepted = ()
    roles_required = ()

    def has_read_permission(self, qs):
        return qs

    def has_change_permission(self, obj):
        return True

    def has_delete_permission(self, obj):
        return True

    def has_add_permission(self, obj):
        return True
