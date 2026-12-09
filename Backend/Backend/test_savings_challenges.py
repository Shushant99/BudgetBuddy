from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from Backend.models import SavingsChallenge, SavingsChallengeWeek, SavingsContribution, SavingsGoal


class SavingsChallengeTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='challenger')
        self.other_user = get_user_model().objects.create_user(username='other-challenger')
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.today = timezone.localdate()
        self.goal = SavingsGoal.objects.create(
            user=self.user,
            name='Emergency fund',
            target_amount='2000.00',
        )

    def create_challenge(self, **payload):
        response = self.client.post(
            '/api/savings-challenges/',
            {
                'goal_id': self.goal.pk,
                'starting_amount': '1.00',
                'start_date': (self.today - timedelta(days=14)).isoformat(),
                **payload,
            },
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def test_challenge_checkins_update_the_linked_goal_and_allow_catchup(self):
        challenge = self.create_challenge()

        self.assertEqual(Decimal(str(challenge['target_amount'])), Decimal('1378.00'))
        self.assertEqual(challenge['current_week'], 3)

        week_one = self.client.post(
            f"/api/savings-challenges/{challenge['id']}/weeks/1/complete/",
            format='json',
        )
        self.assertEqual(week_one.status_code, 201, week_one.data)
        self.assertEqual(week_one.data['completed_weeks'], 1)
        self.assertEqual(Decimal(str(week_one.data['saved_amount'])), Decimal('1.00'))

        week_three = self.client.post(
            f"/api/savings-challenges/{challenge['id']}/weeks/3/complete/",
            format='json',
        )
        self.assertEqual(week_three.status_code, 201, week_three.data)
        self.goal.refresh_from_db()
        self.assertEqual(self.goal.current_amount, Decimal('4.00'))
        self.assertEqual(SavingsContribution.objects.filter(goal=self.goal).count(), 2)

        duplicate = self.client.post(
            f"/api/savings-challenges/{challenge['id']}/weeks/1/complete/",
            format='json',
        )
        self.assertEqual(duplicate.status_code, 409)

        future = self.client.post(
            f"/api/savings-challenges/{challenge['id']}/weeks/4/complete/",
            format='json',
        )
        self.assertEqual(future.status_code, 400)

    def test_challenge_reserves_goal_balance_and_requires_its_checkin_route(self):
        challenge = self.create_challenge()

        ordinary_contribution = self.client.post(
            f'/api/savings-goals/{self.goal.pk}/contribute/',
            {'amount': '1.00', 'tags': []},
            format='json',
        )
        self.assertEqual(ordinary_contribution.status_code, 409)

        linked_contribution = self.client.post(
            f"/api/savings-challenges/{challenge['id']}/weeks/1/complete/",
            format='json',
        )
        contribution_id = linked_contribution.data['weeks'][0]['week_number']
        contribution = SavingsContribution.objects.get(goal=self.goal)

        edited = self.client.patch(
            f'/api/transactions/savings-{contribution.pk}/',
            {'amount': '2.00'},
            format='json',
        )
        self.assertEqual(edited.status_code, 400)

        deleted = self.client.delete(f'/api/transactions/savings-{contribution.pk}/')
        self.assertEqual(deleted.status_code, 204)
        self.assertFalse(SavingsChallengeWeek.objects.filter(week_number=contribution_id).exists())
        self.goal.refresh_from_db()
        self.assertEqual(self.goal.current_amount, Decimal('0.00'))
        self.assertEqual(SavingsChallenge.objects.get(pk=challenge['id']).weeks.count(), 0)

    def test_existing_contribution_edits_cannot_consume_reserved_challenge_balance(self):
        response = self.client.post(
            f'/api/savings-goals/{self.goal.pk}/contribute/',
            {'amount': '100.00', 'tags': []},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        contribution = SavingsContribution.objects.get(goal=self.goal)
        self.create_challenge()

        updated = self.client.patch(
            f'/api/transactions/savings-{contribution.pk}/',
            {'amount': '700.00'},
            format='json',
        )
        self.assertEqual(updated.status_code, 400)
        contribution.refresh_from_db()
        self.assertEqual(contribution.amount, Decimal('100.00'))

    def test_challenge_requires_a_user_owned_goal_with_enough_remaining_balance(self):
        too_small = SavingsGoal.objects.create(
            user=self.user,
            name='Small goal',
            target_amount='1000.00',
        )
        response = self.client.post(
            '/api/savings-challenges/',
            {'goal_id': too_small.pk, 'starting_amount': '1.00'},
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(SavingsChallenge.objects.filter(goal=too_small).exists())

        other_goal = SavingsGoal.objects.create(
            user=self.other_user,
            name='Private goal',
            target_amount='2000.00',
        )
        response = self.client.post(
            '/api/savings-challenges/',
            {'goal_id': other_goal.pk, 'starting_amount': '1.00'},
            format='json',
        )
        self.assertEqual(response.status_code, 404)

    def test_future_challenge_weeks_cannot_be_completed_early(self):
        challenge = self.create_challenge(start_date=(self.today + timedelta(days=7)).isoformat())
        self.assertEqual(challenge['current_week'], 0)

        response = self.client.post(
            f"/api/savings-challenges/{challenge['id']}/weeks/1/complete/",
            format='json',
        )
        self.assertEqual(response.status_code, 400)
