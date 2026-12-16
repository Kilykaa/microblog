import sqlalchemy as sa

from flask_wtf import FlaskForm

from flask import request
from flask_wtf import FlaskForm
from wtforms import StringField
from wtforms.validators import DataRequired
from flask_babel import _, lazy_gettext as _l

from wtforms import (
    StringField,
    PasswordField,
    BooleanField,
    SubmitField,
    TextAreaField
)

from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    ValidationError,
    Length
)

from flask_babel import lazy_gettext as _l
from flask_babel import gettext as _

from app import db
from app.models import User


class EditProfileForm(FlaskForm):
    username = StringField(
        _l('Username'),
        validators=[
            DataRequired(),
            Length(min=1, max=64)
        ]
    )

    about_me = TextAreaField(
        _l('About me'),
        validators=[Length(min=0, max=140)]
    )

    submit = SubmitField(
        _l('Save')
    )

    def __init__(self, original_username, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.original_username = original_username

    def validate_username(self, username):
        if username.data != self.original_username:
            user = db.session.scalar(
                sa.select(User).where(
                    User.username == username.data
                )
            )

            if user is not None:
                raise ValidationError(
                    _('Please use a different username.')
                )


class PostForm(FlaskForm):
    post = TextAreaField(
        _l('Say something'),
        validators=[
            DataRequired(),
            Length(min=1, max=140)
        ]
    )

    submit = SubmitField(
        _l('Submit')
    )


class EmptyForm(FlaskForm):
    submit = SubmitField(
        _l('Submit')
    )

class SearchForm(FlaskForm):
    q = StringField(_l('Search'), validators=[DataRequired()])

    def __init__(self, *args, **kwargs):
        if 'formdata' not in kwargs:
            kwargs['formdata'] = request.args

        if 'meta' not in kwargs:
            kwargs['meta'] = {'csrf': False}

        super(SearchForm, self).__init__(*args, **kwargs)

class MessageForm(FlaskForm):
    message = TextAreaField(
        _l('Message'),
        validators=[
            DataRequired(),
            Length(min=1, max=140)
        ]
    )

    submit = SubmitField(_l('Send'))

class MessageForm(FlaskForm):
    message = TextAreaField(
        _l('Message'),
        validators=[DataRequired(), Length(min=1, max=140)]
    )

    submit = SubmitField(_l('Send'))
