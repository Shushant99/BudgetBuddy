from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from Backend.models import Debt, DebtPayment, Expense


class DebtTrackingTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='debt-owner')
        self.other_user = get_user_model().objects.create_user(username='other-debt-owner')
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.today = timezone.localdate()
        self.payload = {
            'name': 'Car loan',
            'lender': 'Example Bank',
            'debt_type': 'auto_loan',
            'original_amount': '1000.00',
            'current_balance': '100.00',
            'interest_rate': '7.25',
            'minimum_payment': '50.00',
        }

    def create_debt(self, **payload):
        response = self.client.post('/api/debts/', {**self.payload, **payload}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        return response.data['id']

    def test_payment_reduces_balance_and_creates_expense(self):
        debt_id = self.create_debt()

        response = self.client.post(
            f'/api/debts/{debt_id}/payments/',
            {'amount': '25.00', 'paid_on': self.today.isoformat(), 'payment_method': 'upi'},
            format='json',
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Decimal(str(response.data['current_balance'])), Decimal('75.00'))
        self.assertEqual(len(response.data['payments']), 1)
        payment = DebtPayment.objects.get(debt_id=debt_id)
        expense = Expense.objects.get(pk=payment.expense_id)
        self.assertEqual(payment.amount, Decimal('25.00'))
        self.assertEqual(expense.amount, Decimal('25.00'))
        self.assertEqual(expense.category, Expense.Category.OTHER)
        self.assertEqual(expense.payment_method, 'upi')
        self.assertEqual(expense.spent_on, self.today)

        excessive = self.client.post(
            f'/api/debts/{debt_id}/payments/',
            {'amount': '75.01'},
            format='json',
        )
        self.assertEqual(excessive.status_code, 400)
        self.assertEqual(Expense.objects.filter(user=self.user).count(), 1)

    def test_editing_and_deleting_payment_expense_reconciles_balance(self):
        debt_id = self.create_debt()
        created = self.client.post(
            f'/api/debts/{debt_id}/payments/',
            {'amount': '20.00', 'paid_on': self.today.isoformat()},
            format='json',
        )
        expense_id = created.data['payments'][0]['expense_transaction_id']

        updated = self.client.patch(
            f'/api/transactions/{expense_id}/',
            {'amount': '30.00'},
            format='json',
        )
        self.assertEqual(updated.status_code, 200, updated.data)
        debt = Debt.objects.get(pk=debt_id)
        payment = DebtPayment.objects.get(debt_id=debt_id)
        self.assertEqual(debt.current_balance, Decimal('70.00'))
        self.assertEqual(payment.amount, Decimal('30.00'))

        excessive = self.client.patch(
            f'/api/transactions/{expense_id}/',
            {'amount': '110.00'},
            format='json',
        )
        self.assertEqual(excessive.status_code, 400)
        debt.refresh_from_db()
        self.assertEqual(debt.current_balance, Decimal('70.00'))

        deleted = self.client.delete(f'/api/transactions/{expense_id}/')
        self.assertEqual(deleted.status_code, 204)
        debt.refresh_from_db()
        self.assertEqual(debt.current_balance, Decimal('100.00'))
        self.assertFalse(DebtPayment.objects.filter(debt_id=debt_id).exists())
        self.assertFalse(Expense.objects.filter(pk=payment.expense_id).exists())

    def test_debts_and_payment_history_are_user_scoped(self):
        debt_id = self.create_debt()
        other_debt = Debt.objects.create(
            user=self.other_user,
            name='Private loan',
            original_amount='500.00',
            current_balance='300.00',
        )

        self.assertEqual(self.client.get('/api/debts/').data[0]['id'], debt_id)
        self.assertEqual(self.client.get(f'/api/debts/{other_debt.pk}/').status_code, 404)
        self.assertEqual(self.client.delete(f'/api/debts/{other_debt.pk}/').status_code, 404)
        updated = self.client.patch(
            f'/api/debts/{debt_id}/',
            {'current_balance': '90.00', 'due_date': self.today.isoformat()},
            format='json',
        )
        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertEqual(Decimal(str(updated.data['current_balance'])), Decimal('90.00'))

        payment = self.client.post(
            f'/api/debts/{debt_id}/payments/',
            {'amount': '10.00'},
            format='json',
        )
        self.assertEqual(payment.status_code, 201)
        protected = self.client.delete(f'/api/debts/{debt_id}/')
        self.assertEqual(protected.status_code, 409)

    def test_future_payment_date_is_rejected(self):
        debt_id = self.create_debt()
        response = self.client.post(
            f'/api/debts/{debt_id}/payments/',
            {'amount': '10.00', 'paid_on': (self.today.replace(day=1)).isoformat()},
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        response = self.client.post(
            f'/api/debts/{debt_id}/payments/',
            {'amount': '10.00', 'paid_on': (self.today + timedelta(days=1)).isoformat()},
            format='json',
        )
        self.assertEqual(response.status_code, 400)
