from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.db.models import Sum

from Backend.models import Expense, Income, SavingsContribution


ZERO = Decimal('0.00')


def cash_flow_forecast(user, today, current_balance):
    month_cursor = today.replace(day=1)
    history = []
    for _ in range(3):
        month_end = month_cursor - timedelta(days=1)
        month_start = month_end.replace(day=1)
        history.append((month_start, month_end))
        month_cursor = month_start
    history.reverse()

    def total(model, field, start, end):
        return model.objects.filter(
            user=user,
            **{f'{field}__gte': start, f'{field}__lte': end},
        ).aggregate(value=Sum('amount'))['value'] or ZERO

    recorded_months = []
    totals = {'income': ZERO, 'expenses': ZERO, 'savings': ZERO}
    for start, end in history:
        month = {
            'month': start.isoformat(),
            'income': total(Income, 'received_on', start, end),
            'expenses': total(Expense, 'spent_on', start, end),
            'savings': total(SavingsContribution, 'contributed_on', start, end),
        }
        recorded_months.append(month)
        for key in totals:
            totals[key] += month[key]

    history_start = history[0][0]
    history_end = history[-1][1]
    history_days = Decimal((history_end - history_start).days + 1)

    def per_30_days(amount):
        return (amount / history_days * Decimal('30')).quantize(
            Decimal('0.01'),
            rounding=ROUND_HALF_UP,
        )

    average = {key: per_30_days(value) for key, value in totals.items()}
    projected_balance = Decimal(str(current_balance)).quantize(Decimal('0.01'))
    periods = []
    for period_number in range(1, 4):
        net = average['income'] - average['expenses'] - average['savings']
        projected_balance = (projected_balance + net).quantize(Decimal('0.01'))
        periods.append({
            'start_day': (period_number - 1) * 30 + 1,
            'end_day': period_number * 30,
            **average,
            'net': net,
            'projected_balance': projected_balance,
        })

    return {
        'days': 90,
        'current_balance': Decimal(str(current_balance)).quantize(Decimal('0.01')),
        'ending_balance': projected_balance,
        'has_history': any(any(month[key] for key in totals) for month in recorded_months),
        'months_with_activity': sum(
            1 for month in recorded_months if any(month[key] for key in totals)
        ),
        'based_on': recorded_months,
        'average_per_30_days': average,
        'periods': periods,
    }
