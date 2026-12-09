from src.utils import BaseMixin, CreatedByMixin, ReprMixin, db


class Company(BaseMixin, CreatedByMixin, db.Model, ReprMixin):
    name = db.Column(db.String(120), unique=True, nullable=False)
    code = db.Column(db.String(50), unique=True, nullable=False, index=True)
    address = db.Column(db.Text, nullable=False)
    is_active = db.Column(db.Boolean(), nullable=False, default=True)
