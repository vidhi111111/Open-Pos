import os

basedir = os.path.abspath(os.path.dirname(__file__))


class BaseConfig:
    SQLALCHEMY_COMMIT_ON_TEARDOWN = False
    SQLALCHEMY_RECORD_QUERIES = False
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MARSHMALLOW_STRICT = True
    MARSHMALLOW_DATEFORMAT = 'iso'
    SECRET_KEY = os.environ.get('SECRET_KEY', 'jeebly-odms-dev-secret')
    SECURITY_PASSWORD_HASH = 'pbkdf2_sha512'
    SECURITY_PASSWORD_SALT = os.environ.get('SECURITY_PASSWORD_SALT', 'jeebly-odms-dev-salt')
    SECURITY_TRACKABLE = True
    WTF_CSRF_ENABLED = False
    SECURITY_LOGIN_URL = '/api/v1/login/'
    SECURITY_LOGOUT_URL = '/api/v1/logout/'
    SECURITY_TOKEN_AUTHENTICATION_HEADER = 'Authorization'
    SECURITY_TOKEN_MAX_AGE = 86400

    @staticmethod
    def init_app(app):
        pass


class DevConfig(BaseConfig):
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        'POSTGRE_CONNECTION_STRING',
        'postgresql+psycopg2://postgres:vidhi123@localhost:5432/odms_db'
    )


class TestConfig(BaseConfig):
    TESTING = True
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = os.environ.get('TEST_DATABASE_URI', 'sqlite:///:memory:')


class ProdConfig(BaseConfig):
    DEBUG = False
    TESTING = False
    SQLALCHEMY_DATABASE_URI = os.environ.get('PROD_DATABASE_URI')


configs = {
    'dev': DevConfig,
    'testing': TestConfig,
    'prod': ProdConfig,
    'default': DevConfig,
}
