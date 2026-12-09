from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from Backend.models import Expense, Income, SavingsContribution, SavingsGoal
from Backend.serializers import resolve_tags


class TransactionManagementTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='transaction-owner')
        self.other_user = get_user_model().objects.create_user(username='transaction-other')
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_income_and_expense_can_be_edited_and_deleted(self):
        income = Income.objects.create(
            user=self.user, source='Salary', amount='100.00', received_on='2026-01-01',
        )
        expense = Expense.objects.create(
            user=self.user, category='food', description='Groceries',
            amount='20.00', spent_on='2026-01-02',
        )

        income_update = self.client.patch(f'/api/transactions/income-{income.pk}/', {
            'source': 'Bonus',
            'amount': '125.00',
            'received_on': '2026-01-03',
            'notes': 'Quarterly bonus',
        }, format='json')
        self.assertEqual(income_update.status_code, 200, income_update.data)
        income.refresh_from_db()
        self.assertEqual(income.source, 'Bonus')
        self.assertEqual(income.amount, Decimal('125.00'))

        expense_update = self.client.patch(f'/api/transactions/expense-{expense.pk}/', {
            'category': 'transport',
            'description': 'Bus pass',
            'amount': '25.00',
            'spent_on': '2026-01-04',
            'payment_method': 'upi',
        }, format='json')
        self.assertEqual(expense_update.status_code, 200, expense_update.data)
        expense.refresh_from_db()
        self.assertEqual(expense.category, 'transport')
        self.assertEqual(expense.description, 'Bus pass')
        self.assertEqual(expense.amount, Decimal('25.00'))

        self.assertEqual(self.client.delete(f'/api/transactions/income-{income.pk}/').status_code, 204)
        self.assertEqual(self.client.delete(f'/api/transactions/expense-{expense.pk}/').status_code, 204)
        self.assertFalse(Income.objects.filter(pk=income.pk).exists())
        self.assertFalse(Expense.objects.filter(pk=expense.pk).exists())

    def test_savings_contribution_edits_and_deletes_update_goal_balance(self):
        goal = SavingsGoal.objects.create(
            user=self.user,
            name='Emergency fund',
            target_amount='100.00',
            current_amount='100.00',
            status=SavingsGoal.Status.COMPLETED,
        )
        contribution = SavingsContribution.objects.create(
            user=self.user,
            goal=goal,
            amount='10.00',
            contributed_on='2026-01-01',
        )

        excessive = self.client.patch(f'/api/transactions/savings-{contribution.pk}/', {
            'amount': '20.00',
        }, format='json')
        self.assertEqual(excessive.status_code, 400)
        goal.refresh_from_db()
        self.assertEqual(goal.current_amount, Decimal('100.00'))

        update = self.client.patch(f'/api/transactions/savings-{contribution.pk}/', {
            'amount': '5.00',
            'contributed_on': '2026-01-05',
        }, format='json')
        self.assertEqual(update.status_code, 200, update.data)
        contribution.refresh_from_db()
        goal.refresh_from_db()
        self.assertEqual(contribution.amount, Decimal('5.00'))
        self.assertEqual(contribution.contributed_on.isoformat(), '2026-01-05')
        self.assertEqual(goal.current_amount, Decimal('95.00'))
        self.assertEqual(goal.status, SavingsGoal.Status.ACTIVE)

        completed = self.client.patch(f'/api/transactions/savings-{contribution.pk}/', {
            'amount': '10.00',
        }, format='json')
        self.assertEqual(completed.status_code, 200)
        goal.refresh_from_db()
        self.assertEqual(goal.current_amount, Decimal('100.00'))
        self.assertEqual(goal.status, SavingsGoal.Status.COMPLETED)

        deleted = self.client.delete(f'/api/transactions/savings-{contribution.pk}/')
        self.assertEqual(deleted.status_code, 204)
        goal.refresh_from_db()
        self.assertEqual(goal.current_amount, Decimal('90.00'))
        self.assertEqual(goal.status, SavingsGoal.Status.ACTIVE)
        self.assertFalse(SavingsContribution.objects.filter(pk=contribution.pk).exists())

    def test_transactions_are_scoped_to_the_authenticated_user(self):
        income = Income.objects.create(
            user=self.other_user, source='Private income', amount='100.00', received_on='2026-02-01',
        )
        goal = SavingsGoal.objects.create(
            user=self.other_user, name='Private goal', target_amount='100.00',
        )
        contribution = SavingsContribution.objects.create(
            user=self.other_user, goal=goal, amount='10.00', contributed_on='2026-02-02',
        )

        self.assertEqual(self.client.patch(f'/api/transactions/income-{income.pk}/', {'amount': '1'}, format='json').status_code, 404)
        self.assertEqual(self.client.delete(f'/api/transactions/income-{income.pk}/').status_code, 404)
        self.assertEqual(self.client.delete(f'/api/transactions/savings-{contribution.pk}/').status_code, 404)
        self.assertEqual(self.client.delete('/api/transactions/unknown-1/').status_code, 404)

    def test_transaction_list_contains_editable_fields(self):
        expense = Expense.objects.create(
            user=self.user, category='food', description='Lunch', amount='15.00',
            spent_on='2026-03-01', payment_method='cash', notes='Team lunch',
        )
        response = self.client.get('/api/transactions/')

        self.assertEqual(response.status_code, 200)
        row = next(item for item in response.data['results'] if item['id'] == f'expense-{expense.pk}')
        self.assertEqual(row['description'], 'Lunch')
        self.assertEqual(row['category_key'], 'food')
        self.assertEqual(row['payment_method'], 'cash')
        self.assertEqual(row['notes'], 'Team lunch')

    def test_bulk_update_changes_expense_fields_and_tags_on_mixed_records(self):
        income = Income.objects.create(
            user=self.user, source='Salary', amount='100.00', received_on='2026-03-01',
        )
        expense = Expense.objects.create(
            user=self.user, category='food', description='Lunch', amount='15.00',
            spent_on='2026-03-02', payment_method='cash',
        )
        goal = SavingsGoal.objects.create(user=self.user, name='Emergency fund', target_amount='100.00')
        contribution = SavingsContribution.objects.create(
            user=self.user, goal=goal, amount='10.00', contributed_on='2026-03-03',
        )

        response = self.client.patch('/api/transactions/bulk/', {
            'ids': [f'income-{income.pk}', f'expense-{expense.pk}', f'savings-{contribution.pk}'],
            'category': 'transport',
            'payment_method': 'upi',
            'tags': ['Reviewed'],
        }, format='json')

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data, {'updated_count': 3, 'expense_count': 1})
        expense.refresh_from_db()
        self.assertEqual((expense.category, expense.payment_method), ('transport', 'upi'))
        self.assertEqual(set(expense.tags.values_list('name', flat=True)), {'Reviewed'})
        self.assertEqual(set(income.tags.values_list('name', flat=True)), {'Reviewed'})
        self.assertEqual(set(contribution.tags.values_list('name', flat=True)), {'Reviewed'})

    def test_bulk_update_rejects_foreign_transactions_without_partial_updates(self):
        income = Income.objects.create(
            user=self.user, source='Salary', amount='100.00', received_on='2026-03-01',
        )
        foreign_income = Income.objects.create(
            user=self.other_user, source='Private salary', amount='200.00', received_on='2026-03-01',
        )

        response = self.client.patch('/api/transactions/bulk/', {
            'ids': [f'income-{income.pk}', f'income-{foreign_income.pk}'],
            'tags': ['Reviewed'],
        }, format='json')

        self.assertEqual(response.status_code, 404)
        income.refresh_from_db()
        self.assertFalse(income.tags.exists())

    def test_bulk_update_can_clear_existing_tags(self):
        income = Income.objects.create(
            user=self.user, source='Salary', amount='100.00', received_on='2026-03-01',
        )
        income.tags.set(resolve_tags(self.user, ['Existing']))

        response = self.client.patch('/api/transactions/bulk/', {
            'ids': [f'income-{income.pk}'],
            'tags': [],
        }, format='json')

        self.assertEqual(response.status_code, 200, response.data)
        income.refresh_from_db()
        self.assertFalse(income.tags.exists())
