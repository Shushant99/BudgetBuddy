from decimal import Decimal, ROUND_HALF_UP

from Backend.models import InvestmentTrade


CENT = Decimal('0.01')


def calculate_ledger(trades, overrides=None, exclude_id=None):
    overrides = overrides or {}
    ordered = sorted(
        (trade for trade in trades if trade.pk != exclude_id),
        key=lambda trade: (
            overrides.get(trade.pk, {}).get('traded_on', trade.traded_on),
            trade.pk or 0,
        ),
    )
    units = Decimal('0')
    cost_basis = Decimal('0')
    realized = {}

    for trade in ordered:
        changes = overrides.get(trade.pk, {})
        amount = changes.get('total_amount', trade.total_amount)
        if trade.side == InvestmentTrade.Side.BUY:
            units += trade.units
            cost_basis += amount
            realized[trade.pk] = Decimal('0.00')
            continue

        if trade.units > units:
            return None
        removed_basis = (
            cost_basis
            if trade.units == units
            else (cost_basis * trade.units / units).quantize(CENT, rounding=ROUND_HALF_UP)
        )
        removed_basis = min(removed_basis, cost_basis)
        units -= trade.units
        cost_basis -= removed_basis
        realized[trade.pk] = amount - removed_basis

    return {
        'units': units,
        'cost_basis': cost_basis.quantize(CENT),
        'realized': realized,
        'ordered_trades': ordered,
    }


def apply_ledger(investment, ledger):
    investment.held_units = ledger['units']
    investment.cost_basis = ledger['cost_basis']
    investment.save(update_fields=['held_units', 'cost_basis', 'updated_at'])
    for trade in ledger['ordered_trades']:
        gain = ledger['realized'].get(trade.pk, Decimal('0.00'))
        if trade.realized_gain != gain:
            trade.realized_gain = gain
            trade.save(update_fields=['realized_gain'])
