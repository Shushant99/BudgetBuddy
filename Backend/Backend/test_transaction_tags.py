from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from Backend.models import Expense, Income, SavingsContribution, SavingsGoal, Tag


class TransactionTagTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='tag-owner')
        self.other_user = get_user_model().objects.create_user(username='other-tag-owner')
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def add_expense(self, tags):
        return self.client.post('/api/records/', {
            'record_type': 'expense',
            'category': 'food',
            'description': 'Lunch',
            'amount': '15.00',
            'spent_on': '2026-04-01',
            'tags': tags,
        }, format='json')

    def test_expense_tags_are_created_normalized_and_filter_transactions(self):
        expense_response = self.add_expense(['  Travel  ', 'travel', 'Holiday'])
        self.assertEqual(expense_response.status_code, 201, expense_response.data)
        expense_id = Expense.objects.get(user=self.user).pk
        self.assertEqual(set(expense_response.data['tags']), {'Travel', 'Holiday'})
        self.assertEqual(Tag.objects.filter(user=self.user).count(), 2)

        Income.objects.create(
            user=self.user, source='Salary', amount='100.00', received_on='2026-04-01',
        )
        matching = self.client.get('/api/transactions/', {'tag': 'TRAVEL'})
        self.assertEqual(matching.status_code, 200)
        self.assertEqual([row['id'] for row in matching.data['results']], [f'expense-{expense_id}'])
        self.assertEqual(matching.data['results'][0]['tags'], ['Holiday', 'Travel'])

        other_client = APIClient()
        other_client.force_authenticate(user=self.other_user)
        other_client.post('/api/records/', {
            'record_type': 'expense',
            'category': 'food',
            'description': 'Other lunch',
            'amount': '10.00',
            'spent_on': '2026-04-01',
            'tags': ['Travel'],
        }, format='json')
        own_tags = self.client.get('/api/tags/')
        self.assertEqual(own_tags.status_code, 200)
        self.assertEqual({tag['name'] for tag in own_tags.data}, {'Holiday', 'Travel'})

    def test_editing_tags_replaces_associations_and_hides_unused_tag_options(self):
        response = self.add_expense(['Travel'])
        self.assertEqual(response.status_code, 201, response.data)
        expense = Expense.objects.get(user=self.user)

        updated = self.client.patch(
            f'/api/transactions/expense-{expense.pk}/',
            {'tags': ['Books']},
            format='json',
        )
        self.assertEqual(updated.status_code, 200, updated.data)
        expense.refresh_from_db()
        self.assertEqual(list(expense.tags.values_list('name', flat=True)), ['Books'])
        self.assertEqual(
            {tag['name'] for tag in self.client.get('/api/tags/').data},
            {'Books'},
        )
        self.assertEqual(self.client.get('/api/transactions/', {'tag': 'travel'}).data['count'], 0)

    def test_savings_contribution_tags_can_be_added_and_edited(self):
        goal = SavingsGoal.objects.create(
            user=self.user, name='Emergency fund', target_amount='100.00',
        )
        response = self.client.post(
            f'/api/savings-goals/{goal.pk}/contribute/',
            {'amount': '10.00', 'tags': ['Emergency', 'Milestone']},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        contribution = SavingsContribution.objects.get(goal=goal)
        self.assertEqual(set(contribution.tags.values_list('name', flat=True)), {'Emergency', 'Milestone'})

        response = self.client.patch(
            f'/api/transactions/savings-{contribution.pk}/',
            {'tags': ['Long term']},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(list(contribution.tags.values_list('name', flat=True)), ['Long term'])

    def test_too_many_tags_are_rejected(self):
        response = self.add_expense([f'tag-{index}' for index in range(21)])
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Expense.objects.filter(user=self.user).exists())
