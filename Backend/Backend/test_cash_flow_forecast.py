from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from Backend.models import Expense, Income, RecurringPayment, SavingsContribution, SavingsGoal


class CashFlowForecastTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='forecast-owner')
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.today = timezone.localdate()

    def previous_months(self):
        cursor = self.today.replace(day=1)
        months = []
        for _ in range(3):
            end = cursor - timedelta(days=1)
            start = end.replace(day=1)
            months.append((start, end))
            cursor = start
        return reversed(months)

    def test_empty_history_returns_zero_projection(self):
        response = self.client.get('/api/dashboard/')

        self.assertEqual(response.status_code, 200)
        forecast = response.data['cash_flow_forecast']
        self.assertFalse(forecast['has_history'])
        self.assertEqual(forecast['days'], 90)
        self.assertEqual(forecast['ending_balance'], Decimal('0.00'))
        self.assertEqual(len(forecast['periods']), 3)

    def test_uses_three_month_trend_without_adding_scheduled_bills(self):
        goal = SavingsGoal.objects.create(
            user=self.user,
            name='Emergency fund',
            target_amount=Decimal('10000.00'),
        )
        total_historical_days = 0
        for start, end in self.previous_months():
            days = (end - start).days + 1
            total_historical_days += days
            Income.objects.create(
                user=self.user,
                source='Salary',
                amount=Decimal(days * 100),
                received_on=start,
            )
            Expense.objects.create(
                user=self.user,
                category='housing',
                description='Rent',
                amount=Decimal(days * 40),
                spent_on=start,
            )
            SavingsContribution.objects.create(
                user=self.user,
                goal=goal,
                amount=Decimal(days * 10),
                contributed_on=start,
            )

        RecurringPayment.objects.create(
            user=self.user,
            name='Upcoming rent',
            category='housing',
            amount=Decimal('1500.00'),
            frequency='monthly',
            next_due=self.today + timedelta(days=5),
            anchor_day=1,
        )
        other_user = get_user_model().objects.create_user(username='other-forecast-owner')
        Income.objects.create(
            user=other_user,
            source='Other salary',
            amount=Decimal('999999.00'),
            received_on=self.today.replace(day=1) - timedelta(days=1),
        )

        forecast = self.client.get('/api/dashboard/').data['cash_flow_forecast']

        self.assertTrue(forecast['has_history'])
        self.assertEqual(forecast['months_with_activity'], 3)
        self.assertEqual(forecast['average_per_30_days']['income'], Decimal('3000.00'))
        self.assertEqual(forecast['average_per_30_days']['expenses'], Decimal('1200.00'))
        self.assertEqual(forecast['average_per_30_days']['savings'], Decimal('300.00'))
        self.assertEqual(forecast['periods'][0]['net'], Decimal('1500.00'))
        self.assertEqual(
            forecast['ending_balance'],
            Decimal(total_historical_days * 50 + 4500).quantize(Decimal('0.01')),
        )
