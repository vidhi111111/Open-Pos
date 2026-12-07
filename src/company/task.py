import calendar
import re
import secrets
from datetime import datetime
from flask_security.utils import encrypt_password
from sqlalchemy import case, extract, func

from src.utils import db
from src.user.models import Role, User
from .models import Company

CODE_ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'


def generate_company_code(company_name):
    words = re.findall(r'[A-Za-z0-9]+', company_name or '')
    first_name = (words[0].upper() if words else 'COMPANY')[:12]
    now = datetime.utcnow()
    year_month = now.strftime('%Y-%m')

    while True:
        rand_chars = ''.join(secrets.choice(CODE_ALPHABET) for _ in range(4))
        candidate = f"{year_month}-{rand_chars}-{first_name}"
        if not Company.query.filter_by(code=candidate).first():
            return candidate


def attach_company_admin(company, admin_data, created_by=None):
    company_admin_role = Role.query.filter_by(name='company_admin', company_id=None).first()
    if company_admin_role is None:
        company_admin_role = Role(
            name='company_admin',
            description='Company Admin',
            is_system=True,
            scope='COMPANY',
        )
        db.session.add(company_admin_role)
        db.session.flush()

    admin_user = User(
        email=admin_data['admin_email'],
        name=admin_data['admin_name'],
        mobile_number=admin_data['admin_mobile'],
        password=encrypt_password(admin_data['admin_password']),
        active=True,
        confirmed_at=datetime.utcnow(),
        company_id=company.id,
        created_by=created_by,
    )
    admin_user.roles.append(company_admin_role)
    db.session.add(admin_user)
    db.session.flush()
    return admin_user


def get_company_stats(year_param=None):
    now = datetime.utcnow()
    current_year = now.year
    current_month = now.month

    selected_year = current_year
    if year_param is not None:
        try:
            parsed_year = int(year_param)
            if 2000 <= parsed_year <= current_year:
                selected_year = parsed_year
        except (TypeError, ValueError):
            selected_year = current_year

    summary = db.session.query(
        func.count(Company.id).label('total'),
        func.sum(case([(Company.is_active.is_(True), 1)], else_=0)).label('active'),
        func.sum(case([(Company.is_active.is_(False), 1)], else_=0)).label('inactive'),
        func.sum(
            case(
                [(
                    (extract('year', Company.created_on) == current_year)
                    & (extract('month', Company.created_on) == current_month),
                    1,
                )],
                else_=0,
            )
        ).label('current_month_count'),
        func.min(Company.created_on).label('earliest'),
    ).one()

    total = int(summary.total or 0)
    active = int(summary.active or 0)
    inactive = int(summary.inactive or 0)
    current_month_count = int(summary.current_month_count or 0)
    earliest = summary.earliest
    min_year = min(earliest.year, current_year) if earliest else current_year
    available_years = list(range(current_year, min_year - 1, -1))

    rows = (
        db.session.query(
            extract('month', Company.created_on).label('month'),
            func.count(Company.id).label('count'),
        )
        .filter(extract('year', Company.created_on) == selected_year)
        .group_by(extract('month', Company.created_on))
        .all()
    )
    month_counts = {int(r.month): int(r.count) for r in rows if r.month is not None}

    monthly_trend = [
        {
            'month': m,
            'label': calendar.month_abbr[m],
            'count': month_counts.get(m, 0),
        }
        for m in range(1, 13)
    ]

    return {
        'total': total,
        'active': active,
        'inactive': inactive,
        'current_month': {
            'label': calendar.month_abbr[current_month],
            'month': current_month,
            'year': current_year,
            'count': current_month_count,
        },
        'selected_year': selected_year,
        'available_years': available_years,
        'monthly_trend': monthly_trend,
    }
