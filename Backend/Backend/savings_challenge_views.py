from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from Backend.models import (
    SavingsChallenge,
    SavingsChallengeWeek,
    SavingsContribution,
    SavingsGoal,
)
from Backend.notifications import notify_contribution
from Backend.savings_challenge_ledger import (
    CHALLENGE_TOTAL_MULTIPLIER,
    CHALLENGE_TOTAL_WEEKS,
)
from Backend.serializers import SavingsChallengeCreateSerializer, SavingsChallengeSerializer


@api_view(['GET', 'POST'])
def savings_challenge_list(request):
    if request.method == 'GET':
        challenges = (
            SavingsChallenge.objects.filter(user=request.user)
            .select_related('goal')
            .prefetch_related('weeks__contribution')
        )
        return Response(SavingsChallengeSerializer(challenges, many=True).data)

    serializer = SavingsChallengeCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    with transaction.atomic():
        goal = get_object_or_404(
            SavingsGoal.objects.select_for_update(),
            pk=data['goal_id'],
            user=request.user,
            status=SavingsGoal.Status.ACTIVE,
        )
        if SavingsChallenge.objects.filter(goal=goal).exists():
            return Response({'goal_id': ['This savings goal already has a 52-week challenge.']}, status=400)

        target_amount = data['starting_amount'] * CHALLENGE_TOTAL_MULTIPLIER
        remaining_amount = goal.target_amount - goal.current_amount
        if target_amount > remaining_amount:
            return Response(
                {
                    'starting_amount': [
                        f'This challenge saves ₹{target_amount:.2f} in total, but the selected goal has '
                        f'only ₹{remaining_amount:.2f} remaining.'
                    ],
                },
                status=400,
            )

        challenge = SavingsChallenge.objects.create(
            user=request.user,
            goal=goal,
            starting_amount=data['starting_amount'],
            start_date=data['start_date'],
        )
        challenge_id = challenge.pk

    challenge = (
        SavingsChallenge.objects.filter(pk=challenge_id)
        .select_related('goal')
        .prefetch_related('weeks__contribution')
        .get()
    )
    return Response(SavingsChallengeSerializer(challenge).data, status=201)


@api_view(['POST'])
def savings_challenge_week_complete(request, challenge_id, week_number):
    if not 1 <= week_number <= CHALLENGE_TOTAL_WEEKS:
        return Response({'week_number': ['Week number must be between 1 and 52.']}, status=400)

    with transaction.atomic():
        challenge = get_object_or_404(
            SavingsChallenge.objects.select_for_update().select_related('goal'),
            pk=challenge_id,
            user=request.user,
        )
        days_since_start = (timezone.localdate() - challenge.start_date).days
        current_week = 0 if days_since_start < 0 else min((days_since_start // 7) + 1, 52)
        if week_number > current_week:
            return Response({'week_number': ['This challenge week has not started yet.']}, status=400)
        if challenge.weeks.filter(week_number=week_number).exists():
            return Response({'week_number': ['This challenge week is already recorded.']}, status=409)

        goal = get_object_or_404(
            SavingsGoal.objects.select_for_update(),
            pk=challenge.goal_id,
            user=request.user,
        )
        amount = challenge.starting_amount * week_number
        remaining_amount = goal.target_amount - goal.current_amount
        if amount > remaining_amount:
            return Response(
                {'detail': f'This deposit exceeds the linked goal’s remaining ₹{remaining_amount:.2f}.'},
                status=400,
            )

        contribution = SavingsContribution.objects.create(
            user=request.user,
            goal=goal,
            amount=amount,
            contributed_on=timezone.localdate(),
        )
        SavingsChallengeWeek.objects.create(
            challenge=challenge,
            week_number=week_number,
            amount=amount,
            contribution=contribution,
        )
        goal.current_amount += amount
        fields = ['current_amount', 'updated_at']
        if goal.current_amount == goal.target_amount:
            goal.status = SavingsGoal.Status.COMPLETED
            fields.append('status')
        goal.save(update_fields=fields)
        goal.refresh_from_db()
        notify_contribution(request.user, goal, amount)
        challenge_id = challenge.pk

    challenge = (
        SavingsChallenge.objects.filter(pk=challenge_id)
        .select_related('goal')
        .prefetch_related('weeks__contribution')
        .get()
    )
    return Response(SavingsChallengeSerializer(challenge).data, status=201)
