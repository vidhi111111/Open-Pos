from src.utils import BaseMixin, CreatedByMixin, ReprMixin, db

class Company(BaseMixin, CreatedByMixin, db.Model, ReprMixin):
    name = db.Column(db.String(120), unique=True, nullable=False)
    code = db.Column(db.String(50), unique=True, nullable=False, index=True)
    address = db.Column(db.Text, nullable=False)
    is_active = db.Column(db.Boolean(), nullable=False, default=True)

    admin = db.relationship(
        'User',
        primaryjoin=(
            "and_(Company.id == foreign(User.company_id), "
            "exists(select([1]).where(and_(UserRole.user_id == User.id, "
            "Role.id == UserRole.role_id, Role.name == 'company_admin'))))"
        ),
        uselist=False,
        viewonly=True,
    )
