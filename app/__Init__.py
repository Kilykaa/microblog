import os
import logging
from logging.handlers import RotatingFileHandler

from flask import Flask, request, g
from flask_migrate import Migrate
from flask_login import LoginManager
from flask_mail import Mail
from flask_moment import Moment
from flask_babel import Babel, lazy_gettext as _l
from flask_babel import gettext as _

from flask_sqlalchemy import SQLAlchemy

from config import Config


app = Flask(__name__)
app.config.from_object(Config)

db = SQLAlchemy(app)
migrate = Migrate(app, db)

login = LoginManager(app)
login.login_view = 'login'
login.login_message = _l('Please log in to access this page.')

mail = Mail(app)
moment = Moment(app)


def get_locale():
    return 'uk'


babel = Babel(
    app,
    locale_selector=get_locale,
    default_translation_directories=os.path.join(
        app.root_path, 'translations'
    )
)

@app.before_request
def before_request():
    g.locale = str(get_locale())


if not app.debug:

    if not os.path.exists('logs'):
        os.mkdir('logs')

    file_handler = RotatingFileHandler(
        'logs/microblog.log',
        maxBytes=10240,
        backupCount=10
    )

    file_handler.setFormatter(logging.Formatter(
        '%(asctime)s %(levelname)s: %(message)s '
        '[in %(pathname)s:%(lineno)d]'
    ))

    file_handler.setLevel(logging.INFO)

    app.logger.addHandler(file_handler)
    app.logger.setLevel(logging.INFO)

    app.logger.info('Microblog startup')


from app import routes, models, errors, cli