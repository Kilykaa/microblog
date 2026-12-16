
import unittest

from datetime import datetime, timezone, timedelta

from app import create_app, db
from app.models import User, Post, Message
from config import Config


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    WTF_CSRF_ENABLED = False
    SECRET_KEY = 'test-secret-key-for-unit-testing-only'


class UserModelCase(unittest.TestCase):

    def setUp(self):
        self.app = create_app(TestConfig)
        self.app_context = self.app.app_context()
        self.app_context.push()
        db.create_all()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.app_context.pop()

    def test_password_hashing(self):
        user = User(username='test')
        user.set_password('password123')

        self.assertFalse(
            user.check_password('wrongpassword')
        )

        self.assertTrue(
            user.check_password('password123')
        )

    def test_avatar(self):
        user = User(
            username='test',
            email='test@example.com'
        )

        avatar = user.avatar(128)

        self.assertTrue(
            avatar.startswith('https://gravatar.com/avatar/')
        )

        self.assertIn('S=128', avatar)

    def test_follow(self):
        u1 = User(
            username='john',
            email='john@example.com'
        )

        u2 = User(
            username='susan',
            email='susan@example.com'
        )

        db.session.add_all([u1, u2])
        db.session.commit()

        self.assertFalse(u1.is_following(u2))

        u1.follow(u2)
        db.session.commit()

        self.assertTrue(u1.is_following(u2))
        self.assertEqual(u1.following_count(), 1)
        self.assertEqual(u2.followers_count(), 1)

        u1.unfollow(u2)
        db.session.commit()

        self.assertFalse(u1.is_following(u2))
        self.assertEqual(u1.following_count(), 0)
        self.assertEqual(u2.followers_count(), 0)

    def test_reset_password_token(self):
        user = User(
            username='test',
            email='test@example.com'
        )

        db.session.add(user)
        db.session.commit()

        token = user.get_reset_password_token()

        self.assertEqual(
            User.verify_reset_password_token(token),
            user
        )

        self.assertIsNone(
            User.verify_reset_password_token('invalid_token')
        )

    def test_following_posts(self):
        u1 = User(
            username='john',
            email='john@example.com'
        )

        u2 = User(
            username='susan',
            email='susan@example.com'
        )

        u3 = User(
            username='david',
            email='david@example.com'
        )

        db.session.add_all([u1, u2, u3])
        db.session.commit()

        now = datetime.now(timezone.utc)

        p1 = Post(
            body='Post from John',
            author=u1,
            timestamp=now + timedelta(seconds=1)
        )

        p2 = Post(
            body='Post from Susan',
            author=u2,
            timestamp=now + timedelta(seconds=2)
        )

        p3 = Post(
            body='Post from David',
            author=u3,
            timestamp=now + timedelta(seconds=3)
        )

        db.session.add_all([p1, p2, p3])
        db.session.commit()

        u1.follow(u2)
        db.session.commit()

        posts = db.session.scalars(
            u1.following_posts()
        ).all()

        self.assertEqual(posts, [p2, p1])

    def test_user_popup(self):
        user = User(
            username='popup_user',
            email='popup@example.com'
        )

        user.set_password('test_password')

        db.session.add(user)
        db.session.commit()

        client = self.app.test_client()

        # Unauthorized user
        with self.app.app_context():
            response = client.get('/user/popup_user/popup')
            self.assertEqual(response.status_code, 302)

        # Login
        with self.app.app_context():
            response = client.post('/auth/login', data={
                'username': 'popup_user',
                'password': 'test_password'
            })

            self.assertEqual(response.status_code, 302)

        # Existing user
        with self.app.app_context():
            response = client.get('/user/popup_user/popup')

            self.assertEqual(response.status_code, 200)
            self.assertIn(b'popup_user', response.data)

        # Nonexistent user
        with self.app.app_context():
            response = client.get('/user/nonexistent/popup')
            self.assertEqual(response.status_code, 404)

    def test_unread_messages(self):
        u1 = User(
            username='sender',
            email='sender@example.com'
        )

        u2 = User(
            username='recipient',
            email='recipient@example.com'
        )

        db.session.add_all([u1, u2])
        db.session.commit()

        self.assertEqual(u2.unread_message_count(), 0)

        msg = Message(
            author=u1,
            recipient=u2,
            body='Hello!'
        )

        db.session.add(msg)
        db.session.commit()

        self.assertEqual(u2.unread_message_count(), 1)
        self.assertEqual(u1.unread_message_count(), 0)

        u2.last_message_read_time = datetime.now(timezone.utc)
        db.session.commit()

        self.assertEqual(u2.unread_message_count(), 0)

    def test_notifications(self):
        user = User(
            username='notification_user',
            email='notification@example.com'
        )

        db.session.add(user)
        db.session.commit()

        user.add_notification('unread_message_count', 1)
        db.session.commit()

        user.add_notification('unread_message_count', 3)
        db.session.commit()

        notifications = db.session.scalars(
            user.notifications.select()
        ).all()

        self.assertEqual(len(notifications), 1)

        self.assertEqual(
            notifications[0].name,
            'unread_message_count'
        )

        self.assertEqual(
            notifications[0].get_data(),
            3
        )


if __name__ == '__main__':
    unittest.main(verbosity=2)
