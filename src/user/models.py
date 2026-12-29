from flask_security import RoleMixin, UserMixin
from sqlalchemy import UniqueConstraint, text

from src.utils import BaseMixin, CreatedByMixin, ReprMixin, UUIDColumn, db


class UserRole(BaseMixin, db.Model):
    user_id = db.Column(UUIDColumn, db.ForeignKey('user.id', ondelete='CASCADE'), index=True, nullable=False)
    role_id = db.Column(UUIDColumn, db.ForeignKey('role.id', ondelete='CASCADE'), index=True, nullable=False)

    user = db.relationship('User', foreign_keys=[user_id])
    role = db.relationship('Role', foreign_keys=[role_id])

    __table_args__ = (UniqueConstraint('user_id', 'role_id', name='uq_user_role'),)


class RolePermission(BaseMixin, db.Model):
    role_id = db.Column(UUIDColumn, db.ForeignKey('role.id', ondelete='CASCADE'), index=True, nullable=False)
    permission_id = db.Column(UUIDColumn, db.ForeignKey('permission.id', ondelete='CASCADE'), index=True, nullable=False)

    role = db.relationship('Role', foreign_keys=[role_id])
    permission = db.relationship('Permission', foreign_keys=[permission_id])

    __table_args__ = (UniqueConstraint('role_id', 'permission_id', name='uq_role_permission'),)


class Role(BaseMixin, db.Model, RoleMixin, ReprMixin):
    name = db.Column(db.String(80), nullable=False)
    description = db.Column(db.String(255))
    company_id = db.Column(UUIDColumn, db.ForeignKey('company.id', ondelete='CASCADE'), nullable=True, index=True)
    is_system = db.Column(db.Boolean(), nullable=False, default=False, server_default=text('false'))
    scope = db.Column(db.String(20), nullable=False, default='COMPANY', server_default='COMPANY')

    users = db.relationship('User', back_populates='roles', secondary='user_role')
    permissions = db.relationship('Permission', back_populates='roles', secondary='role_permission')

    __table_args__ = (UniqueConstraint('company_id', 'name', name='uq_role_company_name'),)


class User(BaseMixin, CreatedByMixin, db.Model, UserMixin, ReprMixin):
    email = db.Column(db.String(127), unique=True, nullable=False)
    password = db.Column(db.String(255), default='', nullable=False)
    name = db.Column(db.String(55), nullable=False)
    mobile_number = db.Column(db.String(20), unique=True, nullable=False)

    active = db.Column(db.Boolean(), default=True)
    confirmed_at = db.Column(db.DateTime())
    last_login_at = db.Column(db.DateTime())
    current_login_at = db.Column(db.DateTime())
    last_login_ip = db.Column(db.String(45))
    current_login_ip = db.Column(db.String(45))
    login_count = db.Column(db.Integer)

    company_id = db.Column(UUIDColumn, db.ForeignKey('company.id', ondelete='RESTRICT'), nullable=True, index=True)

    company = db.relationship('Company', foreign_keys=[company_id], backref=db.backref('users', lazy='dynamic'))
    roles = db.relationship('Role', back_populates='users', secondary='user_role')

    def has_permission(self, perm_name):
        return any(p.name == perm_name for r in self.roles for p in r.permissions)


class Permission(BaseMixin, db.Model, ReprMixin):
    name = db.Column(db.String(80), unique=True, nullable=False)
    description = db.Column(db.String(255))
    module = db.Column(db.String(30), nullable=False, server_default='general')
    action = db.Column(db.String(30), nullable=False, server_default='view')
    level = db.Column(db.String(20), nullable=False, default='COMPANY', server_default='COMPANY')

    roles = db.relationship('Role', back_populates='permissions', secondary='role_permission')
