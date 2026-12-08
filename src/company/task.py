import calendar
import re
import secrets
from datetime import datetime
from flask_security.utils import hash_password
from sqlalchemy import case, extract, func

from src.utils import db
from src.user.models import Role, User
from .models import Company


class CompanyTask:
    CODE_ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'

    @classmethod
    def generate_code(cls, company_name):
        words = re.findall(r'[A-Za-z0-9]+', company_name or '')
        first_name = (words[0].upper() if words else 'COMPANY')[:12]
        year_month = datetime.utcnow().strftime('%Y-%m')

        while True:
            rand_chars = ''.join(secrets.choice(cls.CODE_ALPHABET) for _ in range(4))
            candidate = f"{year_month}-{rand_chars}-{first_name}"
            if not Company.query.filter_by(code=candidate).first():
                return candidate

    @staticmethod
    def create_company_admin(company_id, admin_data, created_by=None):
        role = Role.query.filter_by(name='company_admin', company_id=None).first()
        if role is None:
            role = Role(name='company_admin', description='Company Admin', is_system=True, scope='COMPANY')
            db.session.add(role)
            db.session.flush()

        admin_user = User(
            email=admin_data['admin_email'],
            name=admin_data['admin_name'],
            mobile_number=admin_data['admin_mobile'],
            password=hash_password(admin_data['admin_password']),
            active=True,
            confirmed_at=datetime.utcnow(),
            company_id=company_id,
            created_by=created_by,
        )
        admin_user.roles.append(role)
        db.session.add(admin_user)
        db.session.flush()
        return admin_user

    @staticmethod
    def get_stats(year_param=None):
        now = datetime.utcnow()
        current_year, current_month = now.year, now.month
        selected_year = current_year
        if year_param is not None:
            try:
                parsed = int(year_param)
                if 2000 <= parsed <= current_year:
                    selected_year = parsed
            except (TypeError, ValueError):
                pass

        summary = db.session.query(
            func.count(Company.id).label('total'),
            func.sum(case([(Company.is_active.is_(True), 1)], else_=0)).label('active'),
            func.sum(case([(Company.is_active.is_(False), 1)], else_=0)).label('inactive'),
            func.sum(
                case(
                    [((extract('year', Company.created_on) == current_year) & (extract('month', Company.created_on) == current_month), 1)],
                    else_=0,
                )
            ).label('current_month_count'),
            func.min(Company.created_on).label('earliest'),
        ).one()

        min_year = min(summary.earliest.year, current_year) if summary.earliest else current_year
        rows = (
            db.session.query(extract('month', Company.created_on).label('month'), func.count(Company.id).label('count'))
            .filter(extract('year', Company.created_on) == selected_year)
            .group_by(extract('month', Company.created_on))
            .all()
        )
        month_counts = {int(r.month): int(r.count) for r in rows if r.month is not None}

        return {
            'total': int(summary.total or 0),
            'active': int(summary.active or 0),
            'inactive': int(summary.inactive or 0),
            'current_month': {
                'label': calendar.month_abbr[current_month],
                'month': current_month,
                'year': current_year,
                'count': int(summary.current_month_count or 0),
            },
            'selected_year': selected_year,
            'available_years': list(range(current_year, min_year - 1, -1)),
            'monthly_trend': [
                {'month': m, 'label': calendar.month_abbr[m], 'count': month_counts.get(m, 0)}
                for m in range(1, 13)
            ],
        }
