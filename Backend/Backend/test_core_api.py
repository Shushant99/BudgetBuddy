from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from Backend.models import Expense, Income, Notification, Profile, SavingsContribution, SavingsGoal


class CoreApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.today = timezone.localdate()

    def signup(self):
        response = self.client.post('/api/signup/', {
            'full_name': 'Test User',
            'email': 'test@example.com',
            'password': 'Strong-test-password-123',
        }, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {response.data['token']}")
        return get_user_model().objects.get(email='test@example.com')

    def test_signup_login_and_logout(self):
        user = self.signup()
        self.assertTrue(Profile.objects.filter(user=user).exists())

        response = self.client.post('/api/login/', {
            'email': 'test@example.com',
            'password': 'Strong-test-password-123',
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertIn('token', response.data)

        response = self.client.post('/api/logout/')
        self.assertEqual(response.status_code, 204)

    def test_dashboard_records_budget_and_savings_goal(self):
        user = self.signup()
        Income.objects.create(
            user=user,
            source='Salary',
            amount=Decimal('5000.00'),
            received_on=self.today,
        )
        Expense.objects.create(
            user=user,
            category='food',
            description='Groceries',
            amount=Decimal('500.00'),
            spent_on=self.today,
        )

        response = self.client.post('/api/records/', {
            'record_type': 'budget',
            'category': 'food',
            'amount': '1000.00',
            'start_date': self.today.replace(day=1).isoformat(),
            'end_date': (self.today.replace(day=28) if self.today.month != 2 else self.today).isoformat(),
        }, format='json')
        self.assertEqual(response.status_code, 201, response.data)

        response = self.client.post('/api/records/', {
            'record_type': 'goal',
            'name': 'Emergency fund',
            'target_amount': '10000.00',
            'current_amount': '1000.00',
            'target_date': (self.today + timedelta(days=90)).isoformat(),
        }, format='json')
        self.assertEqual(response.status_code, 201, response.data)

        response = self.client.get('/api/dashboard/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Decimal(str(response.data['monthly_income'])), Decimal('5000.00'))
        self.assertEqual(Decimal(str(response.data['monthly_expenses'])), Decimal('500.00'))
        self.assertEqual(len(response.data['budgets']), 1)
        self.assertEqual(len(response.data['goals']), 1)

    def test_report_and_csv_export(self):
        user = self.signup()
        Income.objects.create(
            user=user,
            source='Salary',
            amount=Decimal('3000.00'),
            received_on=self.today,
        )
        Expense.objects.create(
            user=user,
            category='transport',
            description='Bus pass',
            amount=Decimal('300.00'),
            spent_on=self.today,
        )
        params = {
            'from_date': self.today.replace(day=1).isoformat(),
            'to_date': self.today.isoformat(),
        }

        response = self.client.get('/api/reports/', params)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Decimal(str(response.data['totals']['income'])), Decimal('3000.00'))
        self.assertEqual(Decimal(str(response.data['totals']['expenses'])), Decimal('300.00'))

        response = self.client.get('/api/reports/export/', params)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response['Content-Type'].startswith('text/csv'))
        self.assertIn(b'Salary', response.content)

    def test_report_includes_same_months_from_previous_year(self):
        user = self.signup()
        other_user = get_user_model().objects.create_user(username='other-report-user')
        Income.objects.create(user=user, source='Salary', amount='1000.00', received_on=date(2024, 1, 15))
        Income.objects.create(user=user, source='Salary', amount='800.00', received_on=date(2023, 1, 15))
        Income.objects.create(user=other_user, source='Private', amount='9000.00', received_on=date(2023, 1, 15))
        Expense.objects.create(
            user=user,
            category=Expense.Category.FOOD,
            description='Groceries',
            amount='300.00',
            spent_on=date(2024, 2, 10),
        )
        Expense.objects.create(
            user=user,
            category=Expense.Category.FOOD,
            description='Groceries',
            amount='200.00',
            spent_on=date(2023, 2, 10),
        )
        goal = SavingsGoal.objects.create(user=user, name='Emergency fund', target_amount='10000.00')
        SavingsContribution.objects.create(
            user=user,
            goal=goal,
            amount='150.00',
            contributed_on=date(2024, 1, 20),
        )
        SavingsContribution.objects.create(
            user=user,
            goal=goal,
            amount='100.00',
            contributed_on=date(2023, 1, 20),
        )

        response = self.client.get('/api/reports/', {
            'from_date': '2024-01-01',
            'to_date': '2024-12-31',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data['by_month']), 12)
        self.assertEqual(len(response.data['previous_by_month']), 12)
        self.assertEqual(response.data['by_month'][0]['month'], '2024-01')
        self.assertEqual(response.data['previous_by_month'][0]['month'], '2023-01')
        self.assertEqual(Decimal(str(response.data['by_month'][0]['income'])), Decimal('1000.00'))
        self.assertEqual(Decimal(str(response.data['previous_by_month'][0]['income'])), Decimal('800.00'))
        self.assertEqual(Decimal(str(response.data['by_month'][0]['savings'])), Decimal('150.00'))
        self.assertEqual(Decimal(str(response.data['previous_by_month'][0]['savings'])), Decimal('100.00'))
        self.assertEqual(Decimal(str(response.data['previous']['income'])), Decimal('800.00'))
        self.assertEqual(Decimal(str(response.data['previous']['left_over'])), Decimal('500.00'))

    def test_notification_read_all_and_delete(self):
        user = self.signup()
        notification = Notification.objects.create(
            user=user,
            title='Test alert',
            message='This is a test notification.',
        )

        response = self.client.post('/api/notifications/read-all/')
        self.assertEqual(response.status_code, 200)
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)

        response = self.client.delete(f'/api/notifications/{notification.pk}/')
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Notification.objects.filter(pk=notification.pk).exists())
