import os

basedir = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-secret-key'
    POSTS_PER_PAGE = 5

    MAIL_SERVER = '127.0.0.1'
    MAIL_PORT = 8025
    MAIL_USERNAME = None
    MAIL_PASSWORD = None 
    LANGUAGES = ['en', 'uk']
    ADMINS = ['admin@microblog.local']

    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'sqlite:///' + os.path.join(basedir, 'app.db')