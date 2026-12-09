from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view
from rest_framework.response import Response

from Backend.investment_ledger import apply_ledger, calculate_ledger
from Backend.models import Expense, Income, Investment, InvestmentTrade
from Backend.notifications import notify_for_record
from Backend.serializers import InvestmentSerializer, InvestmentTradeCreateSerializer


CENT = Decimal('0.01')


@api_view(['GET', 'POST'])
def investment_list(request):
    if request.method == 'GET':
        items = Investment.objects.filter(user=request.user).prefetch_related('trades')
        return Response(InvestmentSerializer(items, many=True).data)

    serializer = InvestmentSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    item = serializer.save(user=request.user)
    return Response(InvestmentSerializer(item).data, status=201)


@api_view(['GET', 'PATCH', 'DELETE'])
def investment_detail(request, investment_id):
    if request.method == 'GET':
        item = get_object_or_404(
            Investment.objects.prefetch_related('trades'),
            pk=investment_id,
            user=request.user,
        )
        return Response(InvestmentSerializer(item).data)

    with transaction.atomic():
        item = get_object_or_404(
            Investment.objects.select_for_update().prefetch_related('trades'),
            pk=investment_id,
            user=request.user,
        )
        if request.method == 'DELETE':
            if item.trades.exists():
                return Response(
                    {'detail': 'An investment with trade history cannot be deleted.'},
                    status=409,
                )
            item.delete()
            return Response(status=204)

        serializer = InvestmentSerializer(item, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        item = serializer.save()
    return Response(InvestmentSerializer(item).data)


@api_view(['POST'])
def investment_trade_create(request, investment_id):
    serializer = InvestmentTradeCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    amount = (data['units'] * data['unit_price']).quantize(CENT, rounding=ROUND_HALF_UP)
    if amount <= 0:
        return Response({'unit_price': ['Trade total must be at least one cent.']}, status=400)

    with transaction.atomic():
        item = get_object_or_404(
            Investment.objects.select_for_update(),
            pk=investment_id,
            user=request.user,
        )
        if data['side'] == InvestmentTrade.Side.SELL and data['units'] > item.held_units:
            return Response(
                {'units': ['You cannot sell more units than you currently hold.']},
                status=400,
            )

        traded_on = data['traded_on']
        if data['side'] == InvestmentTrade.Side.BUY:
            record = Expense.objects.create(
                user=request.user,
                category=Expense.Category.OTHER,
                description=f'Investment buy: {item.name}',
                amount=amount,
                payment_method=data['payment_method'],
                spent_on=traded_on,
                notes=f'{data["units"]} units at {data["unit_price"]} each.',
            )
            trade = InvestmentTrade.objects.create(
                investment=item,
                side=data['side'],
                units=data['units'],
                unit_price=data['unit_price'],
                total_amount=amount,
                traded_on=traded_on,
                expense=record,
            )
            record_kind = 'expense'
        else:
            record = Income.objects.create(
                user=request.user,
                source=f'Investment sale: {item.name}'[:100],
                amount=amount,
                received_on=traded_on,
                notes=f'{data["units"]} units at {data["unit_price"]} each.',
            )
            trade = InvestmentTrade.objects.create(
                investment=item,
                side=data['side'],
                units=data['units'],
                unit_price=data['unit_price'],
                total_amount=amount,
                traded_on=traded_on,
                income=record,
            )
            record_kind = 'income'

        ledger = calculate_ledger(list(item.trades.all()))
        if ledger is None:
            transaction.set_rollback(True)
            return Response(
                {'detail': 'This trade would make the trade history inconsistent.'},
                status=409,
            )
        apply_ledger(item, ledger)
        item.current_price = data['unit_price']
        item.save(update_fields=['current_price', 'updated_at'])
        transaction.on_commit(
            lambda: notify_for_record(request.user, record_kind, record),
            robust=True,
        )
        item_id = item.pk

    item = Investment.objects.prefetch_related('trades').get(pk=item_id, user=request.user)
    return Response(InvestmentSerializer(item).data, status=201)
