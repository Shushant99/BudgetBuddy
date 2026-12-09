from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view
from rest_framework.response import Response

from Backend.models import Income, LentMoney, LentMoneyRepayment, Expense
from Backend.notifications import notify_for_record
from Backend.serializers import (
    LentMoneyCreateSerializer, LentMoneyRepaymentCreateSerializer, LentMoneySerializer,
    LentMoneyUpdateSerializer,
)


@api_view(['GET', 'POST'])
def lent_money_list(request):
    if request.method == 'GET':
        items = LentMoney.objects.filter(user=request.user).prefetch_related('repayments')
        return Response(LentMoneySerializer(items, many=True).data)

    serializer = LentMoneyCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    with transaction.atomic():
        expense = Expense.objects.create(
            user=request.user,
            category=Expense.Category.OTHER,
            description=f'Loan to {data["person_name"]}',
            amount=data['amount'],
            payment_method=data['payment_method'],
            spent_on=data['lent_on'],
            notes=data.get('purpose', ''),
        )
        item = LentMoney.objects.create(
            user=request.user,
            person_name=data['person_name'],
            purpose=data.get('purpose', ''),
            amount=data['amount'],
            outstanding_balance=data['amount'],
            lent_on=data['lent_on'],
            due_date=data.get('due_date'),
            disbursement=expense,
        )
        transaction.on_commit(
            lambda: notify_for_record(request.user, 'expense', expense),
            robust=True,
        )
    return Response(LentMoneySerializer(item).data, status=201)


@api_view(['GET', 'PATCH', 'DELETE'])
def lent_money_detail(request, lent_money_id):
    if request.method == 'GET':
        item = get_object_or_404(
            LentMoney.objects.prefetch_related('repayments'),
            pk=lent_money_id,
            user=request.user,
        )
        return Response(LentMoneySerializer(item).data)

    with transaction.atomic():
        item = get_object_or_404(
            LentMoney.objects.select_for_update().prefetch_related('repayments'),
            pk=lent_money_id,
            user=request.user,
        )
        if request.method == 'DELETE':
            if item.repayments.exists():
                return Response(
                    {'detail': 'A loan with repayment history cannot be deleted.'},
                    status=409,
                )
            item.disbursement.delete()
            return Response(status=204)

        serializer = LentMoneyUpdateSerializer(item, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        item = serializer.save()
    return Response(LentMoneySerializer(item).data)


@api_view(['POST'])
def lent_money_repayment_create(request, lent_money_id):
    serializer = LentMoneyRepaymentCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    amount = serializer.validated_data['amount']

    with transaction.atomic():
        item = get_object_or_404(
            LentMoney.objects.select_for_update(),
            pk=lent_money_id,
            user=request.user,
        )
        if amount > item.outstanding_balance:
            return Response(
                {'amount': ['Repayment cannot exceed the remaining balance.']},
                status=400,
            )

        received_on = serializer.validated_data['received_on']
        income = Income.objects.create(
            user=request.user,
            source=f'Loan repayment from {item.person_name}'[:100],
            amount=amount,
            received_on=received_on,
            notes=f'Repayment for loan to {item.person_name}.',
        )
        item.outstanding_balance -= amount
        item.save(update_fields=['outstanding_balance', 'updated_at'])
        LentMoneyRepayment.objects.create(
            lent_money=item,
            income=income,
            amount=amount,
            received_on=received_on,
        )
        transaction.on_commit(
            lambda: notify_for_record(request.user, 'income', income),
            robust=True,
        )
        item_id = item.pk

    item = LentMoney.objects.prefetch_related('repayments').get(pk=item_id, user=request.user)
    return Response(LentMoneySerializer(item).data, status=201)
