from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient


class PasswordChangeTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='security-owner',
            email='security-owner@example.com',
        )
        self.current_password = 'OldCurrent!592'
        self.user.set_password(self.current_password)
        self.user.save()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def payload(self, **overrides):
        return {
            'current_password': self.current_password,
            'new_password': 'SilverOrbit!739',
            'confirm_password': 'SilverOrbit!739',
            **overrides,
        }

    def test_password_change_requires_authentication(self):
        response = APIClient().post(
            '/api/change-password/',
            self.payload(),
            format='json',
        )

        self.assertEqual(response.status_code, 401)

    def test_password_change_requires_correct_current_password(self):
        response = self.client.post('/api/change-password/', self.payload(current_password='wrong'), format='json')

        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.current_password))

    def test_password_change_requires_matching_new_passwords(self):
        response = self.client.post(
            '/api/change-password/',
            self.payload(confirm_password='DifferentOrbit!951'),
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('confirm_password', response.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.current_password))

    def test_password_change_applies_configured_password_validation(self):
        response = self.client.post(
            '/api/change-password/',
            self.payload(new_password='short', confirm_password='short'),
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('new_password', response.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.current_password))

    def test_password_change_saves_new_password_and_rejects_reuse(self):
        response = self.client.post('/api/change-password/', self.payload(), format='json')

        self.assertEqual(response.status_code, 200, response.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('SilverOrbit!739'))
        self.assertFalse(self.user.check_password(self.current_password))

        reused = self.client.post(
            '/api/change-password/',
            self.payload(
                new_password='SilverOrbit!739',
                confirm_password='SilverOrbit!739',
                current_password='SilverOrbit!739',
            ),
            format='json',
        )
        self.assertEqual(reused.status_code, 400)
        self.assertIn('new_password', reused.data)
