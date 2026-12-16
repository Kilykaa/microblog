import unittest
import sqlalchemy as sa

from app import create_app, db
from app.models import User
from config import Config


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite://'
    WTF_CSRF_ENABLED = False
    ELASTICSEARCH_URL = None
    SECRET_KEY = 'test-secret-key'


class APITestCase(unittest.TestCase):

    def setUp(self):
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()

        with self.app.app_context():
            db.create_all()

            user = User(
                username='tester',
                email='tester@example.com'
            )
            user.set_password('password123')

            other = User(
                username='other',
                email='other@example.com'
            )
            other.set_password('password456')

            db.session.add_all([user, other])
            db.session.commit()

            self.user_id = user.id
            self.other_id = other.id

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def get_token(self):
        response = self.client.post(
            '/api/tokens',
            auth=('tester', 'password123')
        )

        self.assertEqual(response.status_code, 200)

        return response.get_json()['token']

    def auth_headers(self):
        return {
            'Authorization': f'Bearer {self.get_token()}'
        }

    def test_ping(self):
        response = self.client.get('/api/ping')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json()['status'], 'ok'
        )

    def test_create_user(self):
        response = self.client.post('/api/users', json={
            'username': 'newuser',
            'email': 'new@example.com',
            'password': 'newpassword123'
        })

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.get_json()['username'], 'newuser'
        )

        with self.app.app_context():
            user = db.session.scalar(
                sa.select(User).where(
                    User.username == 'newuser'
                )
            )
            self.assertTrue(
                user.check_password('newpassword123')
            )

    def test_duplicate_user(self):
        response = self.client.post('/api/users', json={
            'username': 'tester',
            'email': 'another@example.com',
            'password': 'password123'
        })

        self.assertEqual(response.status_code, 400)

    def test_unauthorized(self):
        response = self.client.get('/api/users')

        self.assertEqual(response.status_code, 401)

    def test_invalid_credentials(self):
        response = self.client.post(
            '/api/tokens',
            auth=('tester', 'wrongpassword')
        )

        self.assertEqual(response.status_code, 401)

    def test_get_users(self):
        response = self.client.get(
            '/api/users?page=1&per_page=1',
            headers=self.auth_headers()
        )

        self.assertEqual(response.status_code, 200)

        data = response.get_json()

        self.assertEqual(len(data['items']), 1)
        self.assertEqual(data['_meta']['total_items'], 2)
        self.assertEqual(data['_meta']['total_pages'], 2)
        self.assertIsNotNone(data['_links']['next'])
        self.assertNotIn('password_hash', data['items'][0])
        self.assertNotIn('email', data['items'][0])

    def test_get_user(self):
        response = self.client.get(
            f'/api/users/{self.user_id}',
            headers=self.auth_headers()
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json()['username'], 'tester'
        )

    def test_user_not_found(self):
        response = self.client.get(
            '/api/users/999999',
            headers=self.auth_headers()
        )

        self.assertEqual(response.status_code, 404)
        self.assertTrue(response.is_json)

    def test_update_user(self):
        response = self.client.put(
            f'/api/users/{self.user_id}',
            headers=self.auth_headers(),
            json={'about_me': 'Python developer'}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json()['about_me'],
            'Python developer'
        )

    def test_update_other_user(self):
        response = self.client.put(
            f'/api/users/{self.other_id}',
            headers=self.auth_headers(),
            json={'about_me': 'Forbidden update'}
        )

        self.assertEqual(response.status_code, 403)

    def test_revoke_token(self):
        headers = self.auth_headers()

        response = self.client.delete(
            '/api/tokens',
            headers=headers
        )

        self.assertEqual(response.status_code, 204)

        response = self.client.get(
            '/api/users',
            headers=headers
        )

        self.assertEqual(response.status_code, 401)


if __name__ == '__main__':
    unittest.main()
