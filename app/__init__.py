
import os
import logging

from logging.handlers import RotatingFileHandler
from elasticsearch import Elasticsearch

from flask import Flask, g
from flask_migrate import Migrate
from flask_login import LoginManager
from flask_mail import Mail
from flask_moment import Moment
from flask_babel import Babel, lazy_gettext as _l
from flask_sqlalchemy import SQLAlchemy

from redis import Redis
import rq

from config import Config


db = SQLAlchemy()
migrate = Migrate()
login = LoginManager()
mail = Mail()
moment = Moment()
babel = Babel()


login.login_view = 'auth.login'

login.login_message = _l(
    'Please log in to access this page.'
)


def get_locale():
    return 'uk'


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Redis
    app.redis = Redis.from_url(
        app.config['REDIS_URL']
    )

    # Черга фонових завдань
    app.task_queue = rq.Queue(
        'microblog-tasks',
        connection=app.redis
    )

    # Elasticsearch
    app.elasticsearch = (
        Elasticsearch([app.config['ELASTICSEARCH_URL']])
        if app.config['ELASTICSEARCH_URL']
        else None
    )

    # Ініціалізація розширень
    db.init_app(app)
    migrate.init_app(app, db)
    login.init_app(app)
    mail.init_app(app)
    moment.init_app(app)

    babel.init_app(
        app,
        locale_selector=get_locale,
        default_translation_directories=os.path.join(
            app.root_path,
            'translations'
        )
    )

    # Blueprint обробки помилок
    from app.errors import bp as errors_bp

    app.register_blueprint(errors_bp)

    # Blueprint авторизації
    from app.auth import bp as auth_bp

    app.register_blueprint(
        auth_bp,
        url_prefix='/auth'
    )

    # Основний Blueprint
    from app.main import bp as main_bp

    app.register_blueprint(main_bp)

    # API Blueprint — Chapter 23
    from app.api import bp as api_bp

    app.register_blueprint(
        api_bp,
        url_prefix='/api'
    )

    # Локалізація
    @app.before_request
    def before_request():
        g.locale = str(get_locale())

    # Логування
    if not app.debug and not app.testing:

        if not os.path.exists('logs'):
            os.mkdir('logs')

        file_handler = RotatingFileHandler(
            'logs/microblog.log',
            maxBytes=10240,
            backupCount=10
        )

        file_handler.setFormatter(
            logging.Formatter(
                '%(asctime)s %(levelname)s: %(message)s '
                '[in %(pathname)s:%(lineno)d]'
            )
        )

        file_handler.setLevel(logging.INFO)

        app.logger.addHandler(file_handler)
        app.logger.setLevel(logging.INFO)
        app.logger.info('Microblog startup')

    return app


from app import models
