from flask import g
from flask_marshmallow import Marshmallow
from marshmallow import ValidationError, pre_load, validate
from marshmallow_sqlalchemy import ModelSchema, ModelSchemaOpts
from sqlalchemy import func

from .models import db

MOBILE_VALIDATOR = validate.Regexp(r'^\d{10}$', error='Mobile number must be exactly 10 digits')


def unique_value(model_getter, column_name, label, lower=False):
    def _validator(value):
        if value is None or value == '':
            return
        model = model_getter() if callable(model_getter) and not hasattr(model_getter, '__table__') else model_getter
        col = getattr(model, column_name)
        cond = func.lower(col) == value.lower() if lower else col == value
        q = model.query.filter(cond)
        exclude_id = getattr(g, '_updating_instance_id', None)
        if exclude_id is not None and hasattr(model, 'id'):
            q = q.filter(model.id != exclude_id)
        if q.first():
            raise ValidationError(f"{label} '{value}' is already registered")
    return _validator


class FlaskMarshmallowFactory(Marshmallow):
    def __init__(self, *args, **kwargs):
        super(FlaskMarshmallowFactory, self).__init__(*args, **kwargs)


ma = FlaskMarshmallowFactory()


class BaseOpts(ModelSchemaOpts):
    def __init__(self, meta):
        if not hasattr(meta, 'sql_session'):
            meta.sqla_session = db.session
        super(BaseOpts, self).__init__(meta)
        self.strip_fields = getattr(meta, 'strip_fields', ())
        self.lower_fields = getattr(meta, 'lower_fields', ())


class BaseSchema(ModelSchema):
    OPTIONS_CLASS = BaseOpts

    @pre_load
    def clean_strings(self, data):
        if not isinstance(data, dict):
            return data
        cleaned = dict(data)
        for key in self.opts.strip_fields:
            if isinstance(cleaned.get(key), str):
                cleaned[key] = cleaned[key].strip()
        for key in self.opts.lower_fields:
            if isinstance(cleaned.get(key), str):
                cleaned[key] = cleaned[key].strip().lower()
        return cleaned
