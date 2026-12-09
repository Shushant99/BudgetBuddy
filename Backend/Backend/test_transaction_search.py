from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from Backend.models import Expense, Income, SavingsContribution, SavingsGoal
from Backend.serializers import resolve_tags


class TransactionSearchTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='transaction-search-owner')
        self.other_user = get_user_model().objects.create_user(username='transaction-search-other')
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.expense = Expense.objects.create(
            user=self.user,
            category='food',
            description='Corner Market',
            amount='42.50',
            spent_on='2026-03-01',
        )
        self.expense.tags.set(resolve_tags(self.user, ['Weekly shop']))

    def test_search_matches_description_category_tag_and_exact_amount(self):
        matching_id = f'expense-{self.expense.pk}'
        for search in ('corner', 'food', 'weekly', '42.50', '42.500', '$42.50'):
            with self.subTest(search=search):
                response = self.client.get('/api/transactions/', {'search': search})
                self.assertEqual(response.status_code, 200)
                self.assertEqual([row['id'] for row in response.data['results']], [matching_id])

    def test_search_can_find_income_source_and_savings_goal(self):
        Income.objects.create(
            user=self.user, source='Consulting income', amount='500.00', received_on='2026-03-02',
        )
        goal = SavingsGoal.objects.create(
            user=self.user, name='Emergency fund', target_amount='1000.00',
        )
        contribution = SavingsContribution.objects.create(
            user=self.user, goal=goal, amount='25.00', contributed_on='2026-03-03',
        )

        income = self.client.get('/api/transactions/', {'search': 'consulting'})
        savings = self.client.get('/api/transactions/', {'search': 'emergency'})
        self.assertEqual([row['id'] for row in income.data['results']], [f'income-{Income.objects.get(user=self.user).pk}'])
        self.assertEqual([row['id'] for row in savings.data['results']], [f'savings-{contribution.pk}'])

    def test_search_amount_is_exact_and_stays_user_scoped(self):
        Expense.objects.create(
            user=self.other_user,
            category='food',
            description='Private market',
            amount='42.50',
            spent_on='2026-03-01',
        )
        exact = self.client.get('/api/transactions/', {'search': '42.50'})
        partial = self.client.get('/api/transactions/', {'search': '42'})
        extra_precision = self.client.get('/api/transactions/', {'search': '42.501'})
        self.assertEqual(exact.data['count'], 1)
        self.assertEqual(exact.data['results'][0]['id'], f'expense-{self.expense.pk}')
        self.assertEqual(partial.data['count'], 0)
        self.assertEqual(extra_precision.data['count'], 0)
