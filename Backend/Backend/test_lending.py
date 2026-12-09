from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from Backend.models import Expense, Income, LentMoney, LentMoneyRepayment


class LendingTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='lender')
        self.other_user = get_user_model().objects.create_user(username='other-lender')
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.today = timezone.localdate()
        self.payload = {
            'person_name': 'Alex',
            'purpose': 'Emergency help',
            'amount': '100.00',
            'lent_on': self.today.isoformat(),
            'payment_method': 'upi',
        }

    def create_loan(self, **payload):
        response = self.client.post('/api/lent-money/', {**self.payload, **payload}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        return response.data['id']

    def repay(self, loan_id, amount='20.00'):
        return self.client.post(
            f'/api/lent-money/{loan_id}/repayments/',
            {'amount': amount, 'received_on': self.today.isoformat(), 'payment_method': 'cash'},
            format='json',
        )

    def test_lending_creates_expense_and_repayment_creates_income(self):
        loan_id = self.create_loan()
        loan = LentMoney.objects.get(pk=loan_id)
        expense = Expense.objects.get(pk=loan.disbursement_id)
        self.assertEqual(expense.amount, Decimal('100.00'))
        self.assertEqual(expense.category, Expense.Category.OTHER)
        self.assertEqual(expense.spent_on, self.today)

        response = self.repay(loan_id, '30.00')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Decimal(str(response.data['outstanding_balance'])), Decimal('70.00'))
        repayment = LentMoneyRepayment.objects.get(lent_money_id=loan_id)
        income = Income.objects.get(pk=repayment.income_id)
        self.assertEqual(income.amount, Decimal('30.00'))
        self.assertEqual(income.source, 'Loan repayment from Alex')
        self.assertEqual(income.received_on, self.today)

        excessive = self.repay(loan_id, '70.01')
        self.assertEqual(excessive.status_code, 400)
        self.assertEqual(Income.objects.filter(user=self.user).count(), 1)

    def test_editing_and_deleting_repayment_income_reconciles_balance(self):
        loan_id = self.create_loan()
        self.assertEqual(self.repay(loan_id).status_code, 201)
        income_id = LentMoneyRepayment.objects.get(lent_money_id=loan_id).income_id

        updated = self.client.patch(
            f'/api/transactions/income-{income_id}/',
            {'amount': '30.00'},
            format='json',
        )
        self.assertEqual(updated.status_code, 200, updated.data)
        loan = LentMoney.objects.get(pk=loan_id)
        repayment = LentMoneyRepayment.objects.get(lent_money_id=loan_id)
        self.assertEqual(loan.outstanding_balance, Decimal('70.00'))
        self.assertEqual(repayment.amount, Decimal('30.00'))

        excessive = self.client.patch(
            f'/api/transactions/income-{income_id}/',
            {'amount': '110.00'},
            format='json',
        )
        self.assertEqual(excessive.status_code, 400)
        loan.refresh_from_db()
        self.assertEqual(loan.outstanding_balance, Decimal('70.00'))

        deleted = self.client.delete(f'/api/transactions/income-{income_id}/')
        self.assertEqual(deleted.status_code, 204)
        loan.refresh_from_db()
        self.assertEqual(loan.outstanding_balance, Decimal('100.00'))
        self.assertFalse(LentMoneyRepayment.objects.filter(lent_money_id=loan_id).exists())

    def test_editing_and_deleting_disbursement_reconciles_or_protects_history(self):
        loan_id = self.create_loan()
        self.assertEqual(self.repay(loan_id).status_code, 201)
        loan = LentMoney.objects.get(pk=loan_id)
        expense_id = loan.disbursement_id

        updated = self.client.patch(
            f'/api/transactions/expense-{expense_id}/',
            {'amount': '110.00'},
            format='json',
        )
        self.assertEqual(updated.status_code, 200, updated.data)
        loan.refresh_from_db()
        self.assertEqual(loan.amount, Decimal('110.00'))
        self.assertEqual(loan.outstanding_balance, Decimal('90.00'))

        too_small = self.client.patch(
            f'/api/transactions/expense-{expense_id}/',
            {'amount': '15.00'},
            format='json',
        )
        self.assertEqual(too_small.status_code, 400)
        self.assertEqual(self.client.delete(f'/api/transactions/expense-{expense_id}/').status_code, 409)

        income_id = LentMoneyRepayment.objects.get(lent_money_id=loan_id).income_id
        self.client.delete(f'/api/transactions/income-{income_id}/')
        deleted = self.client.delete(f'/api/transactions/expense-{expense_id}/')
        self.assertEqual(deleted.status_code, 204)
        self.assertFalse(LentMoney.objects.filter(pk=loan_id).exists())
        self.assertFalse(Expense.objects.filter(pk=expense_id).exists())

    def test_ownership_and_future_dates_are_enforced(self):
        loan_id = self.create_loan()
        other_loan = LentMoney.objects.create(
            user=self.other_user,
            person_name='Private borrower',
            amount='50.00',
            outstanding_balance='50.00',
            lent_on=self.today,
            disbursement=Expense.objects.create(
                user=self.other_user,
                category='other',
                amount='50.00',
                spent_on=self.today,
            ),
        )
        self.assertEqual(self.client.get(f'/api/lent-money/{other_loan.pk}/').status_code, 404)
        self.assertEqual(
            self.client.post(
                f'/api/lent-money/{loan_id}/repayments/',
                {'amount': '1.00', 'received_on': (self.today + timedelta(days=1)).isoformat()},
                format='json',
            ).status_code,
            400,
        )
        self.assertEqual(Income.objects.filter(user=self.user).count(), 0)
