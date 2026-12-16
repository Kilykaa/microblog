from flask import jsonify
from http import HTTPStatus


def error_response(status_code, message=None):
    payload = {
        'error': HTTPStatus(status_code).phrase
    }

    if message:
        payload['message'] = message

    response = jsonify(payload)
    response.status_code = status_code

    return response


def bad_request(message):
    return error_response(400, message)