import sqlalchemy as sa

from flask import jsonify, request, url_for
from sqlalchemy.exc import IntegrityError

from app import db
from app.api import bp
from app.api.auth import token_auth
from app.api.errors import bad_request, error_response
from app.models import User


@bp.route('/ping', methods=['GET'])
def ping():
    return jsonify({
        'status': 'ok',
        'message': 'Microblog API is working'
    })


@bp.route('/users/<int:id>', methods=['GET'])
@token_auth.login_required
def get_user(id):
    user = db.get_or_404(User, id)

    return jsonify(user.to_dict(
        include_email=(token_auth.current_user().id == id)
    ))


@bp.route('/users', methods=['GET'])
@token_auth.login_required
def get_users():
    page = max(1, request.args.get('page', 1, type=int))
    per_page = max(1, min(
        request.args.get('per_page', 10, type=int), 100
    ))

    return jsonify(User.to_collection_dict(
        sa.select(User).order_by(User.id),
        page,
        per_page,
        'api.get_users'
    ))


@bp.route('/users/<int:id>/followers', methods=['GET'])
@token_auth.login_required
def get_followers(id):
    user = db.get_or_404(User, id)

    page = max(1, request.args.get('page', 1, type=int))
    per_page = max(1, min(
        request.args.get('per_page', 10, type=int), 100
    ))

    return jsonify(User.to_collection_dict(
        user.followers.select().order_by(User.id),
        page,
        per_page,
        'api.get_followers',
        id=id
    ))


@bp.route('/users/<int:id>/following', methods=['GET'])
@token_auth.login_required
def get_following(id):
    user = db.get_or_404(User, id)

    page = max(1, request.args.get('page', 1, type=int))
    per_page = max(1, min(
        request.args.get('per_page', 10, type=int), 100
    ))

    return jsonify(User.to_collection_dict(
        user.following.select().order_by(User.id),
        page,
        per_page,
        'api.get_following',
        id=id
    ))


def validate_user_data(data, user=None):
    if not isinstance(data, dict):
        return 'JSON object is required'

    if user is None:
        for field in ['username', 'email', 'password']:
            if field not in data:
                return f'{field} is required'

    for field, max_length in [
        ('username', 64),
        ('email', 120)
    ]:
        if field in data:
            value = data[field]

            if not isinstance(value, str) or not value.strip():
                return f'Invalid {field}'

            if len(value) > max_length:
                return f'{field} is too long'

            query = sa.select(User).where(
                getattr(User, field) == value
            )

            if user is not None:
                query = query.where(User.id != user.id)

            if db.session.scalar(query):
                return f'Please use a different {field}'

    if 'about_me' in data:
        value = data['about_me']

        if value is not None:
            if not isinstance(value, str) or len(value) > 140:
                return 'Invalid about_me'

    if 'password' in data:
        if user is not None:
            return 'Password updates are not supported here'

        if not isinstance(data['password'], str):
            return 'Invalid password'

        if not data['password'].strip():
            return 'Password is required'

    return None


@bp.route('/users', methods=['POST'])
def create_user():
    data = request.get_json(silent=True)

    error = validate_user_data(data)

    if error:
        return bad_request(error)

    user = User()
    user.from_dict(data, new_user=True)

    db.session.add(user)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return bad_request('Unable to create user')

    response = jsonify(user.to_dict())
    response.status_code = 201
    response.headers['Location'] = url_for(
        'api.get_user', id=user.id
    )

    return response


@bp.route('/users/<int:id>', methods=['PUT'])
@token_auth.login_required
def update_user(id):
    if token_auth.current_user().id != id:
        return error_response(403)

    user = db.get_or_404(User, id)
    data = request.get_json(silent=True)

    error = validate_user_data(data, user)

    if error:
        return bad_request(error)

    user.from_dict(data, new_user=False)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return bad_request('Unable to update user')

    return jsonify(user.to_dict(include_email=True))
