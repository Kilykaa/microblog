import redis
import rq

from flask import current_app
from app.search import add_to_index, remove_from_index, query_index
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

import sqlalchemy as sa
import sqlalchemy.orm as so

from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from hashlib import sha256
from time import time
import jwt

import json
from time import time


from flask import current_app

from app import db, login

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

class SearchableMixin:
    @classmethod
    def search(cls, expression, page, per_page):
        ids, total = query_index(
            cls.__tablename__, expression, page, per_page
        )

        if not ids:
            return [], total

        order = {id_: position for position, id_ in enumerate(ids)}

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
        changes = getattr(session, '_search_changes', {})

        for obj in changes.get('add', []):
            if isinstance(obj, SearchableMixin):
                add_to_index(obj.__tablename__, obj)

        for obj in changes.get('update', []):
            if isinstance(obj, SearchableMixin):
                add_to_index(obj.__tablename__, obj)

        for obj in changes.get('delete', []):
            if isinstance(obj, SearchableMixin):
                remove_from_index(obj.__tablename__, obj)

        session._search_changes = {}

    @classmethod
    def reindex(cls):
        for obj in db.session.scalars(sa.select(cls)):
            add_to_index(cls.__tablename__, obj)

class User(UserMixin, db.Model):

    id: so.Mapped[int] = so.mapped_column(primary_key=True)

    username: so.Mapped[str] = so.mapped_column(
        sa.String(64), index=True, unique=True
    )

    tasks: so.WriteOnlyMapped['Task'] = so.relationship(
        back_populates='user'
    )

    email: so.Mapped[str] = so.mapped_column(
        sa.String(120), index=True, unique=True
    )

    password_hash: so.Mapped[Optional[str]] = so.mapped_column(
        sa.String(256)
    )

    about_me: so.Mapped[Optional[str]] = so.mapped_column(
        sa.String(140)
    )

    last_message_read_time: so.Mapped[Optional[datetime]]

    messages_sent: so.WriteOnlyMapped['Message'] = so.relationship(
        foreign_keys='Message.sender_id',
        back_populates='author'
    )

    notifications: so.WriteOnlyMapped['Notification'] = so.relationship(
        back_populates='user'
    )

    messages_received: so.WriteOnlyMapped['Message'] = so.relationship(
        foreign_keys='Message.recipient_id',
        back_populates='recipient'
    )

    last_seen: so.Mapped[Optional[datetime]] = so.mapped_column(
        default=lambda: datetime.now(timezone.utc)
    )

    def launch_task(self, name, description, *args, **kwargs):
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

    def add_notification(self, name, data):
        db.session.execute(
            self.notifications.delete().where(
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

    def unread_message_count(self):
        last_read = self.last_message_read_time or datetime(1900, 1, 1)

        query = sa.select(sa.func.count(Message.id)).where(
            Message.recipient_id == self.id,
            Message.timestamp > last_read
        )

        return db.session.scalar(query)

    posts: so.WriteOnlyMapped['Post'] = so.relationship(
        back_populates='author'
    )

    following: so.WriteOnlyMapped['User'] = so.relationship(
        secondary=followers,
        primaryjoin=(followers.c.follower_id == id),
        secondaryjoin=(followers.c.followed_id == id),
        back_populates='followers'
    )

    followers: so.WriteOnlyMapped['User'] = so.relationship(
        secondary=followers,
        primaryjoin=(followers.c.followed_id == id),
        secondaryjoin=(followers.c.follower_id == id),
        back_populates='following'
    )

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
                options={'require': ['exp', 'reset_password']}
            )

            user_id = data['reset_password']

        except jwt.InvalidTokenError:
            return None

        return db.session.get(User, user_id)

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

    def avatar(self, size):
        digest = sha256(
            self.email.strip().lower().encode('utf-8')
        ).hexdigest()

        return f'https://gravatar.com/avatar/{digest}?d=identicon&S={size}'

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        if not self.password_hash:
            return False

        return check_password_hash(self.password_hash, password)

    def __repr__(self):
        return f'<User {self.username}>'


class Post(SearchableMixin, db.Model):
    __searchable__ = ['body']

    language: so.Mapped[Optional[str]] = so.mapped_column(sa.String(5))

    id: so.Mapped[int] = so.mapped_column(primary_key=True)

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

    author: so.Mapped[User] = so.relationship(
        back_populates='posts'
    )

    def __repr__(self):
        return f'<Post {self.body}>'


@login.user_loader
def load_user(id):
    return db.session.get(User, int(id))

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

class Message(db.Model):
    id: so.Mapped[int] = so.mapped_column(primary_key=True)

    sender_id: so.Mapped[int] = so.mapped_column(
        sa.ForeignKey(User.id), index=True
    )

    recipient_id: so.Mapped[int] = so.mapped_column(
        sa.ForeignKey(User.id), index=True
    )

    body: so.Mapped[str] = so.mapped_column(sa.String(140))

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

class Notification(db.Model):
    id: so.Mapped[int] = so.mapped_column(primary_key=True)

    name: so.Mapped[str] = so.mapped_column(
        sa.String(128), index=True
    )

    user_id: so.Mapped[int] = so.mapped_column(
        sa.ForeignKey(User.id), index=True
    )

    timestamp: so.Mapped[float] = so.mapped_column(
        index=True, default=time
    )

    payload_json: so.Mapped[str] = so.mapped_column(
        sa.Text
    )

    user: so.Mapped[User] = so.relationship(
        back_populates='notifications'
    )

    def get_data(self):
        return json.loads(self.payload_json)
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
        sa.ForeignKey(User.id),
        index=True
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