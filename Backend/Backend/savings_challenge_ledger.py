from decimal import Decimal


CHALLENGE_TOTAL_WEEKS = 52
CHALLENGE_TOTAL_MULTIPLIER = CHALLENGE_TOTAL_WEEKS * (CHALLENGE_TOTAL_WEEKS + 1) // 2


def remaining_challenge_amount(challenge):
    completed = set(challenge.weeks.values_list('week_number', flat=True))
    return sum(
        (
            challenge.starting_amount * week_number
            for week_number in range(1, CHALLENGE_TOTAL_WEEKS + 1)
            if week_number not in completed
        ),
        Decimal('0.00'),
    )
