import os
from datetime import datetime
import click
from dotenv import load_dotenv
from flask_migrate import Migrate
from sqlalchemy import text

load_dotenv()

from src import api, bp, configs, create_app, db, ma, security

config_name = os.environ.get('PYTH_SRVR', 'default')
config = configs.get(config_name, configs['default'])

app = create_app(__name__, config, extensions=[api, db, ma, security], blueprints=[bp])
migrate = Migrate(app, db)


@app.shell_context_processor
def make_shell_context():
    return dict(app=app, db=db, ma=ma, config=config)


@app.cli.command('create-db')
def create_db():
    if db.engine.dialect.name == 'postgresql':
        db.session.execute(text('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"'))
        db.session.commit()
    db.create_all()
    print('Database tables created successfully.')


@app.cli.command('seed-rbac')
def seed_rbac_command():
    from src.user.task import seed_rbac
    summary = seed_rbac()
    print(
        f"Seeded {summary['permissions']} permissions "
        f"(super_admin={summary['super_admin_permissions']}, "
        f"company_admin={summary['company_admin_permissions']})."
    )


@app.cli.command('create-super-admin')
@click.option('-e', '--email', required=True, help='Super Admin email address')
@click.option('-p', '--password', required=True, help='Super Admin password')
@click.option('-n', '--name', default='Super Admin', help='Super Admin name')
@click.option('-m', '--mobile', default='971500000001', help='Mobile number')
def create_super_admin(email, password, name, mobile):
    from flask_security.utils import encrypt_password
    from src.utils.security import user_data_store
    from src.user.models import Role, User
    from src.user.task import seed_rbac

    seed_rbac()
    role = Role.query.filter_by(name='super_admin', company_id=None).first()

    clean_email = email.strip().lower()
    user = User.query.filter_by(email=clean_email).first()
    if user is None:
        user = user_data_store.create_user(email=clean_email, name=name.strip(), mobile_number=mobile.strip())

    user.password = encrypt_password(password)
    user.active = True
    user.confirmed_at = user.confirmed_at or datetime.utcnow()
    if role and role not in user.roles:
        user.roles.append(role)

    db.session.commit()
    print(f"Super Admin '{clean_email}' ready.")


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=True)
