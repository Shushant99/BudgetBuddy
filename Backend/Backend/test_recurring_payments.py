from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase, SimpleTestCase
from django.utils import timezone
from rest_framework.test import APIClient
from Backend.models import Expense, Profile, RecurringPayment, Income
from Backend.recurrence import next_occurrence
from Backend.notifications import sync_time_based_alerts
from Backend.models import Notification


class CalendarTests(SimpleTestCase):
    def test_month_end_anchor(self):
        feb = next_occurrence(date(2026, 1, 31), 'monthly', 31)
        self.assertEqual(feb, date(2026, 2, 28))
        self.assertEqual(next_occurrence(feb, 'monthly', 31), date(2026, 3, 31))

    def test_leap_year_and_other_intervals(self):
        self.assertEqual(next_occurrence(date(2024, 2, 29), 'yearly', 29), date(2025, 2, 28))
        self.assertEqual(next_occurrence(date(2026, 11, 30), 'quarterly', 30), date(2027, 2, 28))
        self.assertEqual(next_occurrence(date(2026, 12, 28), 'weekly', 28), date(2027, 1, 4))


class RecurringPaymentTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='owner')
        self.other = get_user_model().objects.create_user(username='other')
        self.profile = Profile.objects.create(user=self.user, email_alerts=False)
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.today = timezone.localdate()
        self.url = '/api/recurring-payments/'
        self.payload = {'name': 'Rent', 'category': 'housing', 'amount': '1000.00', 'payment_method': 'upi',
                        'frequency': 'monthly', 'next_due': self.today.isoformat()}

    def create_bill(self, **kwargs):
        response = self.client.post(self.url, {**self.payload, **kwargs}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        return response.data['id']

    def test_schedule_does_not_spend_and_pay_records_once(self):
        pk = self.create_bill()
        self.assertFalse(Expense.objects.filter(user=self.user).exists())
        response = self.client.post(f'{self.url}{pk}/pay/', {'expected_due': self.today.isoformat()}, format='json')
        self.assertEqual(response.status_code, 200)
        expense = Expense.objects.get(user=self.user)
        self.assertEqual(expense.amount, Decimal('1000.00'))
        self.assertEqual(expense.payment_method, 'upi')
        self.assertEqual(expense.spent_on, self.today)
        payment = RecurringPayment.objects.get(pk=pk)
        self.assertEqual(payment.next_due, next_occurrence(self.today, 'monthly', self.today.day))
        repeat = self.client.post(f'{self.url}{pk}/pay/', {'expected_due': self.today.isoformat()}, format='json')
        self.assertEqual(repeat.status_code, 409)
        self.assertEqual(Expense.objects.filter(user=self.user).count(), 1)
        self.assertEqual(self.client.delete(f'{self.url}{pk}/').status_code, 204)
        self.assertTrue(Expense.objects.filter(pk=expense.pk).exists())

    def test_isolation_and_future_bill(self):
        pk = self.create_bill(next_due=(self.today + timedelta(days=1)).isoformat())
        self.assertEqual(self.client.post(f'{self.url}{pk}/pay/', {'expected_due': (self.today + timedelta(days=1)).isoformat()}, format='json').status_code, 400)
        self.client.force_authenticate(user=self.other)
        self.assertEqual(self.client.get(self.url).data['results'], [])
        self.assertEqual(self.client.delete(f'{self.url}{pk}/').status_code, 404)
        self.assertEqual(self.client.post(f'{self.url}{pk}/pay/', {'expected_due': self.today.isoformat()}, format='json').status_code, 404)

    def test_invalid_amount(self):
        response = self.client.post(self.url, {**self.payload, 'amount': '-1'}, format='json')
        self.assertEqual(response.status_code, 400)

    def test_premium_gate_and_bill_forecast(self):
        self.create_bill(frequency='weekly')
        Income.objects.create(user=self.user, source='Salary', amount=10000, received_on=self.today)
        self.assertIsNone(self.client.get('/api/dashboard/').data['premium_insights'])
        self.profile.is_premium = True
        self.profile.save(update_fields=['is_premium'])
        data = self.client.get('/api/dashboard/').data['premium_insights']
        self.assertEqual(data['due_next_30_days'], Decimal('5000'))
        self.assertEqual(data['balance_after_bills'], Decimal('5000'))
        self.assertEqual(len(data['history']), 4)
        self.assertEqual(data['recorded_savings_rate'], 0)

    def test_reminder_only_for_premium_and_deduplicated(self):
        self.create_bill()
        sync_time_based_alerts(self.user)
        self.assertFalse(Notification.objects.filter(user=self.user, dedupe_key__startswith='recur:').exists())
        self.profile.is_premium = True
        self.profile.save(update_fields=['is_premium'])
        sync_time_based_alerts(self.user)
        sync_time_based_alerts(self.user)
        self.assertEqual(Notification.objects.filter(user=self.user, dedupe_key__startswith='recur:').count(), 1)
