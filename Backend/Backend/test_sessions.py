import hashlib
import importlib
from datetime import timedelta
from types import SimpleNamespace

from django.apps import apps
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from Backend.auth_sessions import LOGIN_HISTORY_LIMIT
from Backend.models import LoginHistory, UserSession


class SessionSecurityTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='session-user',
            email='session-user@example.com',
            password='Strong-session-password-123',
        )

    def login(self, user_agent):
        return self.client.post(
            '/api/login/',
            {'email': self.user.email, 'password': 'Strong-session-password-123'},
            format='json',
            HTTP_USER_AGENT=user_agent,
            REMOTE_ADDR='203.0.113.10',
        )

    def client_for(self, token):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Token {token}')
        return client

    def test_logins_create_separate_sessions_and_revoke_only_the_selected_session(self):
        first_login = self.login('Browser One')
        second_login = self.login('Browser Two')

        self.assertEqual(first_login.status_code, 200)
        self.assertEqual(second_login.status_code, 200)
        self.assertNotEqual(first_login.data['token'], second_login.data['token'])
        self.assertEqual(UserSession.objects.filter(user=self.user).count(), 2)
        self.assertEqual(LoginHistory.objects.filter(user=self.user).count(), 2)

        first_client = self.client_for(first_login.data['token'])
        sessions = first_client.get('/api/sessions/')
        self.assertEqual(sessions.status_code, 200)
        self.assertEqual(len(sessions.data), 2)
        current = next(session for session in sessions.data if session['is_current'])
        other = next(session for session in sessions.data if not session['is_current'])
        self.assertEqual(current['user_agent'], 'Browser One')
        self.assertEqual(current['ip_address'], '203.0.113.10')
        self.assertEqual(
            first_client.get('/api/login-history/').data[0]['user_agent'],
            'Browser Two',
        )

        revoked = first_client.delete(f"/api/sessions/{other['id']}/")
        self.assertEqual(revoked.status_code, 200)
        self.assertFalse(revoked.data['revoked_current'])
        self.assertEqual(first_client.get('/api/sessions/').status_code, 200)
        self.assertEqual(self.client_for(second_login.data['token']).get('/api/sessions/').status_code, 401)
        self.assertEqual(UserSession.objects.filter(user=self.user).count(), 1)

    def test_logout_revokes_only_its_own_session(self):
        first_login = self.login('Browser One')
        second_login = self.login('Browser Two')
        first_client = self.client_for(first_login.data['token'])
        second_client = self.client_for(second_login.data['token'])

        self.assertEqual(first_client.post('/api/logout/').status_code, 204)
        self.assertEqual(first_client.get('/api/sessions/').status_code, 401)
        self.assertEqual(second_client.get('/api/sessions/').status_code, 200)

    def test_login_history_keeps_only_the_latest_hundred_events(self):
        LoginHistory.objects.bulk_create([
            LoginHistory(
                user=self.user,
                created_at=timezone.now() - timedelta(days=200 - index),
                user_agent=f'Old browser {index}',
            )
            for index in range(LOGIN_HISTORY_LIMIT)
        ])

        response = self.login('Latest Browser')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(LoginHistory.objects.filter(user=self.user).count(), LOGIN_HISTORY_LIMIT)
        self.assertEqual(
            self.client_for(response.data['token']).get('/api/login-history/').data[0]['user_agent'],
            'Latest Browser',
        )

    def test_revoking_the_current_session_reports_that_the_client_must_sign_out(self):
        login = self.login('Current Browser')
        client = self.client_for(login.data['token'])
        session = client.get('/api/sessions/').data[0]

        response = client.delete(f"/api/sessions/{session['id']}/")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['revoked_current'])
        self.assertEqual(client.get('/api/sessions/').status_code, 401)

    def test_revoke_other_sessions_keeps_the_current_session_active(self):
        first_login = self.login('Browser One')
        second_login = self.login('Browser Two')
        first_client = self.client_for(first_login.data['token'])

        response = first_client.delete('/api/sessions/others/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['revoked_count'], 1)
        self.assertEqual(first_client.get('/api/sessions/').status_code, 200)
        self.assertEqual(self.client_for(second_login.data['token']).get('/api/sessions/').status_code, 401)

    def test_sessions_and_login_history_are_scoped_to_the_signed_in_user(self):
        login = self.login('My Browser')
        other_user = get_user_model().objects.create_user(username='another-session-user')
        other_session = UserSession.objects.create(
            user=other_user,
            token_hash='c' * 64,
            user_agent='Private Browser',
        )
        LoginHistory.objects.create(user=other_user, user_agent='Private Login')
        client = self.client_for(login.data['token'])

        self.assertEqual(len(client.get('/api/sessions/').data), 1)
        history = client.get('/api/login-history/').data
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]['user_agent'], 'My Browser')
        self.assertEqual(client.delete(f'/api/sessions/{other_session.pk}/').status_code, 404)

    def test_legacy_token_migration_preserves_access_without_retaining_plaintext(self):
        legacy_key = 'b' * 40
        Token.objects.create(user=self.user, key=legacy_key)
        migration = importlib.import_module('Backend.migrations.0014_migrate_legacy_auth_tokens')

        migration.migrate_legacy_tokens(apps, SimpleNamespace(connection=connection))

        self.assertFalse(Token.objects.filter(key=legacy_key).exists())
        self.assertTrue(UserSession.objects.filter(
            user=self.user,
            token_hash=hashlib.sha256(legacy_key.encode()).hexdigest(),
        ).exists())
        response = self.client_for(legacy_key).get('/api/sessions/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]['user_agent'], migration.LEGACY_USER_AGENT)
