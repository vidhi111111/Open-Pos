import re
from abc import abstractproperty
from typing import TypeVar

from flask import jsonify, make_response, request
from flask_restful import Api, Resource
from flask_security import auth_token_required, roles_accepted, roles_required

from .blue_prints import bp
from .exceptions import CustomException, ResourceNotFound, SQLIntegrityError, SQlOperationalError
from .methods import BulkUpdate, Create, Delete, Fetch, List, Update
from .models import db
from .resource import AssociationModelResource, ModelResource
from .security import active_tenant_required

ModelResourceType = TypeVar('ModelResourceType', bound=ModelResource)
AssociationModelResourceType = TypeVar('AssociationModelResourceType', bound=AssociationModelResource)


def to_underscore(name):
    s1 = re.sub('(.)([A-Z][a-z]+)', r'\1_\2', name)
    return re.sub('([a-z0-9])([A-Z])', r'\1_\2', s1).lower()


class ApiFactory(Api):
    def init_app(self, app):
        super(ApiFactory, self).init_app(app)

    def register(self, **kwargs):
        def decorator(klass):
            document_name = klass.get_resource().model.__name__.lower()
            name = kwargs.pop('name', document_name)
            url = kwargs.pop('url', '/%s' % to_underscore(klass.get_resource().model.__name__))
            endpoint = to_underscore(klass.__name__)
            view_func = klass.as_view(name)
            methods = klass.api_methods

            for method in methods:
                rule = f"{url}/<string:slug>" if method.slug else url
                self.app.add_url_rule(
                    rule,
                    endpoint=endpoint,
                    view_func=view_func,
                    methods=[method.method],
                    **kwargs
                )
            return klass

        return decorator


api = ApiFactory(bp)


class BaseView(Resource):
    api_methods = [BulkUpdate, List, Fetch, Create, Delete, Update]

    def __init__(self):
        if self.get_resource() is not None:
            self.resource = self.get_resource()()
            self.add_method_decorator()

    @classmethod
    @abstractproperty
    def get_resource(cls) -> ModelResourceType:
        pass

    def add_method_decorator(self):
        self.method_decorators = []
        if self.resource.auth_required:
            if self.resource.roles_required:
                self.method_decorators.append(roles_required(*[i for i in self.resource.roles_required]))
            if self.resource.roles_accepted:
                self.method_decorators.append(roles_accepted(*[i for i in self.resource.roles_accepted]))
            self.method_decorators.append(active_tenant_required)
            self.method_decorators.append(auth_token_required)

    def get(self, slug=None):
        if slug:
            obj = self.resource.has_read_permission(
                self.resource.model.query.filter(self.resource.model.id == slug)
            ).first()
            if obj:
                dumped = self.resource.dump_object(obj, many=False)
                return make_response(jsonify({'success': True, 'data': dumped, **dumped}), 200)
            return make_response(jsonify({'error': True, 'message': 'Resource not found'}), 404)

        objects = self.resource.apply_filters(queryset=self.resource.model.query, **request.args)
        objects = self.resource.has_read_permission(objects)

        if '__order_by' in request.args:
            objects = self.resource.apply_ordering(objects, request.args['__order_by'])

        resources = objects.paginate(page=self.resource.page, per_page=self.resource.limit, error_out=False)
        items = self.resource.dump_object(resources.items, many=True) if resources.items else []
        return make_response(jsonify({
            'success': True,
            'data': items,
            'total': resources.total,
        }), 200)

    def post(self):
        try:
            data, status = self.resource.save_resource()
        except (SQLIntegrityError, SQlOperationalError) as exc:
            db.session.rollback()
            exc.message['error'] = True
            return make_response(jsonify(exc.message), exc.status)
        return make_response(jsonify(data), status)

    def put(self, slug=None):
        if slug:
            from src.audit import record_log
            obj = self.resource.has_read_permission(
                self.resource.model.query.filter(self.resource.model.id == slug)
            ).first()
            if not obj:
                mod = self.resource.model.__name__.lower()
                record_log(mod, f"UPDATE_{mod.upper()}", 'FAILED', 404, 'Resource not found', failure_stage='NOT_FOUND', entity_id=slug)
                return make_response(jsonify({'error': True, 'message': 'Resource not found'}), 404)
            try:
                data, status = self.resource.update_single_resource(obj)
            except (SQLIntegrityError, SQlOperationalError) as exc:
                db.session.rollback()
                exc.message['error'] = True
                return make_response(jsonify(exc.message), exc.status)
            return make_response(jsonify(data), status)

        try:
            data, status = self.resource.update_resource()
        except (SQLIntegrityError, SQlOperationalError) as exc:
            db.session.rollback()
            exc.message['error'] = True
            return make_response(jsonify(exc.message), exc.status)
        return make_response(jsonify(data), status)

    def patch(self, slug):
        return self.put(slug=slug)

    def delete(self, slug):
        from src.audit import record_log
        mod = self.resource.model.__name__.lower()
        obj = self.resource.has_read_permission(
            self.resource.model.query.filter(self.resource.model.id == slug)
        ).first()
        if not obj:
            record_log(mod, f"DELETE_{mod.upper()}", 'FAILED', 404, 'Resource not found', failure_stage='NOT_FOUND', entity_id=slug)
            return make_response(jsonify({'error': True, 'message': 'Resource not found'}), 404)
        data, status = self.resource.delete_resource(obj, slug)
        return make_response(jsonify(data), status)


class AssociationView(Resource):
    api_methods = [Create, List, Fetch]

    def __init__(self):
        if self.get_resource is not None:
            self.resource = self.get_resource()()
            self.add_method_decorator()

    @abstractproperty
    def get_resource(self) -> AssociationModelResourceType:
        pass

    def add_method_decorator(self):
        self.method_decorators = []
        if self.resource.auth_required:
            if self.resource.roles_required:
                self.method_decorators.append(roles_required(*[i for i in self.resource.roles_required]))
            if self.resource.roles_accepted:
                self.method_decorators.append(roles_accepted(*[i for i in self.resource.roles_accepted]))
            self.method_decorators.append(active_tenant_required)
            self.method_decorators.append(auth_token_required)

    def get(self, slug=None):
        if slug:
            obj = self.resource.has_read_permission(
                self.resource.model.query.filter(self.resource.model.id == slug)
            ).first()
            if obj:
                return make_response(jsonify(
                    self.resource.schema(
                        exclude=tuple(self.resource.obj_exclude),
                        only=tuple(self.resource.obj_only) or None
                    ).dump(obj, many=False).data
                ), 200)
            return make_response(jsonify({'error': True, 'message': 'Resource not found'}), 404)

        objects = self.resource.apply_filters(queryset=self.resource.model.query, **request.args)
        objects = self.resource.has_read_permission(objects)
        if '__order_by' in request.args:
            objects = self.resource.apply_ordering(objects, request.args['__order_by'])
        resources = objects.paginate(page=self.resource.page, per_page=self.resource.limit, error_out=False)
        items = self.resource.schema(
            exclude=tuple(self.resource.obj_exclude),
            only=tuple(self.resource.obj_only) or None
        ).dump(resources.items, many=True).data if resources.items else []
        return make_response(jsonify({'success': True, 'data': items, 'total': resources.total}), 200)

    def post(self):
        raw_json = request.get_json(silent=True) or []
        data = raw_json if isinstance(raw_json, list) else [raw_json]
        for item in data:
            try:
                db.session.begin_nested()
                action = item.get('__action')
                if action == 'add':
                    self.resource.add_relation(item)
                elif action == 'update':
                    self.resource.update_relation(item)
                elif action == 'remove':
                    self.resource.remove_relation(item)
            except (ResourceNotFound, SQLIntegrityError, SQlOperationalError, CustomException) as exc:
                db.session.rollback()
                exc.message['error'] = True
                return make_response(jsonify(exc.message), exc.status)
        db.session.commit()
        return make_response(jsonify({'success': True, 'message': 'Updated Successfully', 'data': data}), 200)
