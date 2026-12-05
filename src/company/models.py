from src.utils import BaseMixin, ReprMixin, UUIDColumn, db


class Company(BaseMixin, db.Model, ReprMixin):
    name = db.Column(db.String(120), unique=True, nullable=False)
    code = db.Column(db.String(50), unique=True, nullable=False, index=True)
    address = db.Column(db.Text, nullable=False)
    is_active = db.Column(db.Boolean(), nullable=False, default=True)

    created_by = db.Column(
        UUIDColumn,
        db.ForeignKey('user.id', use_alter=True, name='fk_company_created_by', ondelete='SET NULL'),
        nullable=True,
    )

    creator = db.relationship('User', foreign_keys=[created_by])
