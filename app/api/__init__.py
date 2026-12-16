from flask import Blueprint
from werkzeug.exceptions import HTTPException

bp = Blueprint('api', __name__)

from app.api import users, errors, tokens
from app.api.errors import error_response


@bp.errorhandler(404)
def not_found(error):
    return error_response(404, 'Resource not found')


@bp.errorhandler(500)
def internal_error(error):
    return error_response(500)


@bp.errorhandler(HTTPException)
def handle_http_error(error):
    return error_response(
        error.code,
        error.description
    )
