from datetime import timedelta
from decimal import Decimal
from django.db.models import Sum
from Backend.models import Expense, Income, RecurringPayment, SavingsContribution
from Backend.recurrence import next_occurrence


def premium_insights(user, today, income, expenses, savings, balance):
    """Three completed months + current month; scheduled obligations, not a bank forecast."""
    def month_total(model, field, start, end):
        return model.objects.filter(user=user, **{f'{field}__gte': start, f'{field}__lte': end}).aggregate(total=Sum('amount'))['total'] or Decimal('0')

    history = []
    end = today.replace(day=1) - timedelta(days=1)
    for _ in range(3):
        start = end.replace(day=1)
        history.append({'month': start.isoformat(), 'income': month_total(Income, 'received_on', start, end),
                        'expenses': month_total(Expense, 'spent_on', start, end),
                        'savings': month_total(SavingsContribution, 'contributed_on', start, end)})
        end = start - timedelta(days=1)
    history.reverse()
    history.append({'month': today.replace(day=1).isoformat(), 'income': income, 'expenses': expenses, 'savings': savings, 'partial': True})
    overdue = upcoming = Decimal('0')
    horizon = today + timedelta(days=30)
    for payment in RecurringPayment.objects.filter(user=user, next_due__lte=horizon):
        due = payment.next_due
        while due <= horizon:
            if due < today:
                overdue += payment.amount
            else:
                upcoming += payment.amount
            due = next_occurrence(due, payment.frequency, payment.anchor_day)
    return {'history': history, 'recorded_savings_rate': round(savings / income * 100, 1) if income else None,
            'expense_ratio': round(expenses / income * 100, 1) if income else None,
            'overdue': overdue, 'due_next_30_days': upcoming, 'balance_after_bills': balance - overdue - upcoming}
