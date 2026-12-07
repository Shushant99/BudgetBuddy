"""Calendar math with a fixed original day (Jan 31 → Feb 28 → Mar 31)."""
from calendar import monthrange
from datetime import date, timedelta


def next_occurrence(due, frequency, anchor_day):
    if frequency == 'weekly':
        return due + timedelta(days=7)
    offset = {'monthly': 1, 'quarterly': 3, 'yearly': 12}[frequency]
    year, month0 = divmod(due.year * 12 + due.month - 1 + offset, 12)
    month = month0 + 1
    return date(year, month, min(anchor_day, monthrange(year, month)[1]))
