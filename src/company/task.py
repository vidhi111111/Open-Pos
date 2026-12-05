import calendar
import re
import secrets
from datetime import datetime
from flask_security.utils import encrypt_password
from sqlalchemy import extract, func

from src.utils import db
from src.utils.exceptions import CustomException
from src.user.models import Role, User
from .models import Company

CODE_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'


def generate_company_code(company_name):
    words = re.findall(r'[A-Za-z0-9]+', company_name or '')
    initials = ''.join(word[0].upper() for word in words)[:10] or 'CMP'
    date_part = datetime.utcnow().strftime('%d%y')

    while True:
        suffix = ''.join(secrets.choice(CODE_ALPHABET) for _ in range(4))
        candidate = f"{initials}{date_part}-{suffix}"
        if not Company.query.filter_by(code=candidate).first():
            return candidate


def attach_company_admin(company, admin_data, created_by=None):
    email = (admin_data.get('admin_email') or '').strip().lower()
    mobile = (admin_data.get('admin_mobile') or '').strip()
    name = (admin_data.get('admin_name') or '').strip()
    raw_password = admin_data.get('admin_password') or ''

    if not email or not mobile or not name or not raw_password:
        raise CustomException(
            data={},
            message='Initial Company Admin details are required',
            operation='Creating Company Admin',
            status=400,
        )

    if User.query.filter(func.lower(User.email) == email).first():
        raise CustomException(
            data={'admin_email': email},
            message=f"Admin email '{email}' is already registered",
            operation='Creating Company Admin',
            status=400,
        )

    if User.query.filter(User.mobile_number == mobile).first():
        raise CustomException(
            data={'admin_mobile': mobile},
            message=f"Admin mobile number '{mobile}' is already registered",
            operation='Creating Company Admin',
            status=400,
        )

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
        email=email,
        name=name,
        mobile_number=mobile,
        password=encrypt_password(raw_password),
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

    total = Company.query.count()
    active = Company.query.filter_by(is_active=True).count()
    inactive = Company.query.filter_by(is_active=False).count()

    current_month_count = Company.query.filter(
        extract('year', Company.created_on) == current_year,
        extract('month', Company.created_on) == current_month,
    ).count()

    earliest = db.session.query(func.min(Company.created_on)).scalar()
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
