
import json
import secrets
import jwt
import rq
import redis

from datetime import datetime, timezone, timedelta
from typing import Optional
from hashlib import sha256
from time import time
from uuid import uuid4

import sqlalchemy as sa
import sqlalchemy.orm as so

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from flask import current_app, url_for
from flask_login import UserMixin

from app import db, login
from app.search import (
    add_to_index,
    remove_from_index,
    query_index
)


# =========================
# Followers
# =========================

followers = sa.Table(
    'followers',
    db.metadata,
    sa.Column(
        'follower_id',
        sa.Integer,
        sa.ForeignKey('user.id'),
        primary_key=True
    ),
    sa.Column(
        'followed_id',
        sa.Integer,
        sa.ForeignKey('user.id'),
        primary_key=True
    )
)


# =========================
# Elasticsearch
# =========================

class SearchableMixin:

    @classmethod
    def search(cls, expression, page, per_page):
        ids, total = query_index(
            cls.__tablename__,
            expression,
            page,
            per_page
        )

        if not ids:
            return [], total

        order = {
            id_: position
            for position, id_ in enumerate(ids)
        }

        query = (
            sa.select(cls)
            .where(cls.id.in_(ids))
            .order_by(sa.case(order, value=cls.id))
        )

        return db.session.scalars(query), total

    @classmethod
    def before_commit(cls, session):
        session._search_changes = {
            'add': list(session.new),
            'update': list(session.dirty),
            'delete': list(session.deleted)
        }

    @classmethod
    def after_commit(cls, session):
        changes = getattr(
            session, '_search_changes', {}
        )

        for obj in changes.get('add', []):
            if isinstance(obj, SearchableMixin):
                add_to_index(obj.__tablename__, obj)

        for obj in changes.get('update', []):
            if isinstance(obj, SearchableMixin):
                add_to_index(obj.__tablename__, obj)

        for obj in changes.get('delete', []):
            if isinstance(obj, SearchableMixin):
                remove_from_index(
                    obj.__tablename__, obj
                )

        session._search_changes = {}

    @classmethod
    def reindex(cls):
        for obj in db.session.scalars(sa.select(cls)):
            add_to_index(cls.__tablename__, obj)


# =========================
# API Pagination
# =========================

class PaginatedAPIMixin:

    @staticmethod
    def to_collection_dict(
        query, page, per_page, endpoint, **kwargs
    ):
        resources = db.paginate(
            query,
            page=page,
            per_page=per_page,
            error_out=False
        )

        return {
            'items': [
                item.to_dict()
                for item in resources.items
            ],
            '_meta': {
                'page': page,
                'per_page': per_page,
                'total_pages': resources.pages,
                'total_items': resources.total
            },
            '_links': {
                'self': url_for(
                    endpoint,
                    page=page,
                    per_page=per_page,
                    **kwargs
                ),
                'next': url_for(
                    endpoint,
                    page=page + 1,
                    per_page=per_page,
                    **kwargs
                ) if resources.has_next else None,

                'prev': url_for(
                    endpoint,
                    page=page - 1,
                    per_page=per_page,
                    **kwargs
                ) if resources.has_prev else None
            }
        }


# =========================
# User
# =========================

class User(PaginatedAPIMixin, UserMixin, db.Model):

    id: so.Mapped[int] = so.mapped_column(
        primary_key=True
    )

    username: so.Mapped[str] = so.mapped_column(
        sa.String(64),
        index=True,
        unique=True
    )

    email: so.Mapped[str] = so.mapped_column(
        sa.String(120),
        index=True,
        unique=True
    )

    password_hash: so.Mapped[Optional[str]] = (
        so.mapped_column(sa.String(256))
    )

    about_me: so.Mapped[Optional[str]] = (
        so.mapped_column(sa.String(140))
    )

    last_seen: so.Mapped[Optional[datetime]] = (
        so.mapped_column(
            default=lambda: datetime.now(timezone.utc)
        )
    )

    # Private messages

    last_message_read_time: so.Mapped[
        Optional[datetime]
    ] = so.mapped_column()

    # API authentication tokens

    token: so.Mapped[Optional[str]] = so.mapped_column(
        sa.String(32),
        index=True,
        unique=True
    )

    token_expiration: so.Mapped[
        Optional[datetime]
    ] = so.mapped_column(sa.DateTime)

    # Relationships

    posts: so.WriteOnlyMapped['Post'] = (
        so.relationship(back_populates='author')
    )

    following: so.WriteOnlyMapped['User'] = (
        so.relationship(
            secondary=followers,
            primaryjoin=(followers.c.follower_id == id),
            secondaryjoin=(followers.c.followed_id == id),
            back_populates='followers'
        )
    )

    followers: so.WriteOnlyMapped['User'] = (
        so.relationship(
            secondary=followers,
            primaryjoin=(followers.c.followed_id == id),
            secondaryjoin=(followers.c.follower_id == id),
            back_populates='following'
        )
    )

    messages_sent: so.WriteOnlyMapped['Message'] = (
        so.relationship(
            foreign_keys='Message.sender_id',
            back_populates='author'
        )
    )

    messages_received: so.WriteOnlyMapped['Message'] = (
        so.relationship(
            foreign_keys='Message.recipient_id',
            back_populates='recipient'
        )
    )

    notifications: so.WriteOnlyMapped['Notification'] = (
        so.relationship(back_populates='user')
    )

    tasks: so.WriteOnlyMapped['Task'] = (
        so.relationship(back_populates='user')
    )

    def __repr__(self):
        return f'<User {self.username}>'

    # =========================
    # Password
    # =========================

    def set_password(self, password):
        self.password_hash = generate_password_hash(
            password
        )

    def check_password(self, password):
        if not self.password_hash:
            return False

        return check_password_hash(
            self.password_hash,
            password
        )

    # =========================
    # Avatar
    # =========================

    def avatar(self, size):
        digest = sha256(
            self.email.strip().lower().encode('utf-8')
        ).hexdigest()

        return (
            f'https://gravatar.com/avatar/{digest}'
            f'?d=identicon&S={size}'
        )

    # =========================
    # Followers
    # =========================

    def is_following(self, user):
        query = self.following.select().where(
            User.id == user.id
        )

        return db.session.scalar(query) is not None

    def follow(self, user):
        if self.id != user.id and not self.is_following(user):
            self.following.add(user)

    def unfollow(self, user):
        if self.is_following(user):
            self.following.remove(user)

    def followers_count(self):
        query = sa.select(sa.func.count()).select_from(
            self.followers.select().subquery()
        )

        return db.session.scalar(query)

    def following_count(self):
        query = sa.select(sa.func.count()).select_from(
            self.following.select().subquery()
        )

        return db.session.scalar(query)

    def following_posts(self):
        return (
            sa.select(Post)
            .outerjoin(
                followers,
                sa.and_(
                    followers.c.followed_id == Post.user_id,
                    followers.c.follower_id == self.id
                )
            )
            .where(
                sa.or_(
                    Post.user_id == self.id,
                    followers.c.follower_id == self.id
                )
            )
            .order_by(Post.timestamp.desc())
        )

    # =========================
    # Password reset
    # =========================

    def get_reset_password_token(self, expires_in=600):
        payload = {
            'reset_password': self.id,
            'exp': time() + expires_in
        }

        return jwt.encode(
            payload,
            current_app.config['SECRET_KEY'],
            algorithm='HS256'
        )

    @staticmethod
    def verify_reset_password_token(token):
        try:
            data = jwt.decode(
                token,
                current_app.config['SECRET_KEY'],
                algorithms=['HS256'],
                options={
                    'require': [
                        'exp',
                        'reset_password'
                    ]
                }
            )

            user_id = data['reset_password']

        except jwt.InvalidTokenError:
            return None

        return db.session.get(User, user_id)

    # =========================
    # Private messages
    # =========================

    def unread_message_count(self):
        last_read_time = (
            self.last_message_read_time
            or datetime(1900, 1, 1)
        )

        query = (
            sa.select(sa.func.count())
            .select_from(
                self.messages_received.select()
                .where(Message.timestamp > last_read_time)
                .subquery()
            )
        )

        return db.session.scalar(query)

    # =========================
    # Notifications
    # =========================

    def add_notification(self, name, data):
        db.session.execute(
            sa.delete(Notification).where(
                Notification.user_id == self.id,
                Notification.name == name
            )
        )

        notification = Notification(
            name=name,
            payload_json=json.dumps(data),
            user=self
        )

        db.session.add(notification)

        return notification

    # =========================
    # Background tasks
    # =========================

    def launch_task(
        self, name, description, *args, **kwargs
    ):
        task_id = str(uuid4())

        task = Task(
            id=task_id,
            name=name,
            description=description,
            user=self
        )

        db.session.add(task)
        db.session.commit()

        try:
            current_app.task_queue.enqueue(
                'app.tasks.' + name,
                args=(self.id, *args),
                kwargs=kwargs,
                job_id=task_id
            )

        except redis.exceptions.RedisError:
            db.session.delete(task)
            db.session.commit()
            raise

        return task

    def get_tasks_in_progress(self):
        query = self.tasks.select().where(
            Task.complete == False
        )

        return db.session.scalars(query).all()

    def get_task_in_progress(self, name):
        query = self.tasks.select().where(
            Task.name == name,
            Task.complete == False
        )

        return db.session.scalar(query)

    # =========================
    # API Serialization
    # =========================

    def to_dict(self, include_email=False):
        last_seen = self.last_seen

        if last_seen and last_seen.tzinfo is None:
            last_seen = last_seen.replace(
                tzinfo=timezone.utc
            )

        data = {
            'id': self.id,
            'username': self.username,
            'last_seen': (
                last_seen.isoformat()
                if last_seen else None
            ),
            'about_me': self.about_me,
            'post_count': db.session.scalar(
                sa.select(sa.func.count())
                .select_from(
                    self.posts.select().subquery()
                )
            ),
            'follower_count': self.followers_count(),
            'following_count': self.following_count(),
            '_links': {
                'self': url_for(
                    'api.get_user',
                    id=self.id
                ),
                'avatar': self.avatar(128)
            }
        }

        if include_email:
            data['email'] = self.email

        return data

    def from_dict(self, data, new_user=False):
        for field in ['username', 'email', 'about_me']:
            if field in data:
                setattr(self, field, data[field])

        if new_user and 'password' in data:
            self.set_password(data['password'])

    # =========================
    # API Tokens
    # =========================

    def get_token(self, expires_in=3600):
        now = datetime.now(timezone.utc)

        if self.token and self.token_expiration:
            expiration = self.token_expiration

            if expiration.tzinfo is None:
                expiration = expiration.replace(
                    tzinfo=timezone.utc
                )

            if expiration > now + timedelta(seconds=60):
                return self.token

        self.token = secrets.token_urlsafe(24)

        self.token_expiration = now + timedelta(
            seconds=expires_in
        )

        db.session.add(self)

        return self.token

    def revoke_token(self):
        self.token_expiration = (
            datetime.now(timezone.utc)
            - timedelta(seconds=1)
        )

    @staticmethod
    def check_token(token):
        if not token:
            return None

        user = db.session.scalar(
            sa.select(User).where(
                User.token == token
            )
        )

        if user is None or user.token_expiration is None:
            return None

        expiration = user.token_expiration

        if expiration.tzinfo is None:
            expiration = expiration.replace(
                tzinfo=timezone.utc
            )

        if expiration <= datetime.now(timezone.utc):
            return None

        return user


# =========================
# Post
# =========================

class Post(SearchableMixin, db.Model):

    __searchable__ = ['body']

    id: so.Mapped[int] = so.mapped_column(
        primary_key=True
    )

    body: so.Mapped[str] = so.mapped_column(
        sa.String(140)
    )

    timestamp: so.Mapped[datetime] = so.mapped_column(
        index=True,
        default=lambda: datetime.now(timezone.utc)
    )

    user_id: so.Mapped[int] = so.mapped_column(
        sa.ForeignKey(User.id),
        index=True
    )

    language: so.Mapped[Optional[str]] = (
        so.mapped_column(sa.String(5))
    )

    author: so.Mapped[User] = so.relationship(
        back_populates='posts'
    )

    def __repr__(self):
        return f'<Post {self.body}>'


# =========================
# Message
# =========================

class Message(db.Model):

    id: so.Mapped[int] = so.mapped_column(
        primary_key=True
    )

    sender_id: so.Mapped[int] = so.mapped_column(
        sa.ForeignKey(User.id),
        index=True
    )

    recipient_id: so.Mapped[int] = so.mapped_column(
        sa.ForeignKey(User.id),
        index=True
    )

    body: so.Mapped[str] = so.mapped_column(
        sa.String(140)
    )

    timestamp: so.Mapped[datetime] = so.mapped_column(
        index=True,
        default=lambda: datetime.now(timezone.utc)
    )

    author: so.Mapped[User] = so.relationship(
        foreign_keys=[sender_id],
        back_populates='messages_sent'
    )

    recipient: so.Mapped[User] = so.relationship(
        foreign_keys=[recipient_id],
        back_populates='messages_received'
    )

    def __repr__(self):
        return f'<Message {self.body}>'


# =========================
# Notification
# =========================

class Notification(db.Model):

    id: so.Mapped[int] = so.mapped_column(
        primary_key=True
    )

    name: so.Mapped[str] = so.mapped_column(
        sa.String(128),
        index=True
    )

    user_id: so.Mapped[int] = so.mapped_column(
        sa.ForeignKey(User.id),
        index=True
    )

    timestamp: so.Mapped[float] = so.mapped_column(
        index=True,
        default=time
    )

    payload_json: so.Mapped[str] = so.mapped_column(
        sa.Text
    )

    user: so.Mapped[User] = so.relationship(
        back_populates='notifications'
    )

    def get_data(self):
        return json.loads(self.payload_json)

    def __repr__(self):
        return f'<Notification {self.name}>'


# =========================
# Background Task
# =========================

class Task(db.Model):

    id: so.Mapped[str] = so.mapped_column(
        sa.String(36),
        primary_key=True
    )

    name: so.Mapped[str] = so.mapped_column(
        sa.String(128),
        index=True
    )

    description: so.Mapped[str] = so.mapped_column(
        sa.String(128)
    )

    user_id: so.Mapped[int] = so.mapped_column(
        sa.ForeignKey(User.id), index=True
    )

    complete: so.Mapped[bool] = so.mapped_column(
        default=False
    )

    user: so.Mapped[User] = so.relationship(
        back_populates='tasks'
    )

    def get_rq_job(self):
        try:
            return rq.job.Job.fetch(
                self.id,
                connection=current_app.redis
            )

        except (
            redis.exceptions.RedisError,
            rq.exceptions.NoSuchJobError
        ):
            return None

    def get_progress(self):
        job = self.get_rq_job()

        if job is not None:
            return job.meta.get('progress', 0)

        return 100 if self.complete else 0

    def __repr__(self):
        return f'<Task {self.name}>'


# =========================
# Flask Login
# =========================

@login.user_loader
def load_user(id):
    return db.session.get(User, int(id))


# =========================
# SQLAlchemy Events
# =========================

sa.event.listen(
    db.session,
    'before_commit',
    SearchableMixin.before_commit
)

sa.event.listen(
    db.session,
    'after_commit',
    SearchableMixin.after_commit
)
