import json
import re
import uuid
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import TypeDecorator, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.declarative import declared_attr

db = SQLAlchemy()

UUIDColumn = UUID(as_uuid=False).with_variant(db.String(36), 'sqlite')


class JSONColumn(TypeDecorator):
    impl = db.Text
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == 'postgresql':
            return dialect.type_descriptor(JSONB())
        return dialect.type_descriptor(db.Text())

    def process_bind_param(self, value, dialect):
        if value is None or dialect.name == 'postgresql':
            return value
        return json.dumps(value)

    def process_result_value(self, value, dialect):
        if value is None or dialect.name == 'postgresql':
            return value
        if isinstance(value, str):
            try:
                return json.loads(value)
            except ValueError:
                return value
        return value


def to_underscore(name):
    s1 = re.sub('(.)([A-Z][a-z]+)', r'\1_\2', name)
    return re.sub('([a-z0-9])([A-Z])', r'\1_\2', s1).lower()


class BaseMixin(object):

    @declared_attr
    def __tablename__(cls):
        return to_underscore(cls.__name__)

    id = db.Column(UUIDColumn, index=True, primary_key=True, default=lambda: str(uuid.uuid4()))
    created_on = db.Column(db.DateTime, default=datetime.utcnow, server_default=text('current_timestamp'))
    updated_on = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        server_default=text('current_timestamp')
    )


class CreatedByMixin(object):

    @declared_attr
    def created_by(cls):
        return db.Column(
            UUIDColumn,
            db.ForeignKey('user.id', use_alter=True, name=f'fk_{cls.__tablename__}_created_by', ondelete='SET NULL'),
            nullable=True,
        )


class ReprMixin(object):
    __repr_fields__ = ['id', 'name']

    def __repr__(self):
        fields = {f: getattr(self, f, '<BLANK>') for f in self.__repr_fields__}
        pattern = ' '.join(['{0}={{{0}}}'.format(f) for f in self.__repr_fields__])
        return '<{} {}>'.format(self.__class__.__name__, pattern.format(**fields))
