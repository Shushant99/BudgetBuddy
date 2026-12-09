from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view
from rest_framework.response import Response

from Backend.models import Debt, DebtPayment, Expense
from Backend.notifications import notify_for_record
from Backend.serializers import DebtPaymentCreateSerializer, DebtSerializer


@api_view(['GET', 'POST'])
def debt_list(request):
    if request.method == 'GET':
        debts = Debt.objects.filter(user=request.user).prefetch_related('payments')
        return Response(DebtSerializer(debts, many=True).data)

    serializer = DebtSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    debt = serializer.save(user=request.user)
    return Response(DebtSerializer(debt).data, status=201)


@api_view(['GET', 'PATCH', 'DELETE'])
def debt_detail(request, debt_id):
    if request.method == 'GET':
        debt = get_object_or_404(
            Debt.objects.prefetch_related('payments'),
            pk=debt_id,
            user=request.user,
        )
        return Response(DebtSerializer(debt).data)

    with transaction.atomic():
        debt = get_object_or_404(
            Debt.objects.select_for_update().prefetch_related('payments'),
            pk=debt_id,
            user=request.user,
        )
        if request.method == 'DELETE':
            if debt.payments.exists():
                return Response(
                    {'detail': 'A debt with payment history cannot be deleted.'},
                    status=409,
                )
            debt.delete()
            return Response(status=204)

        serializer = DebtSerializer(debt, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        debt = serializer.save()
    return Response(DebtSerializer(debt).data)


@api_view(['POST'])
def debt_payment_create(request, debt_id):
    serializer = DebtPaymentCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    amount = serializer.validated_data['amount']

    with transaction.atomic():
        debt = get_object_or_404(
            Debt.objects.select_for_update(),
            pk=debt_id,
            user=request.user,
        )
        if amount > debt.current_balance:
            return Response(
                {'amount': ['Payment cannot exceed the current debt balance.']},
                status=400,
            )

        paid_on = serializer.validated_data['paid_on']
        expense = Expense.objects.create(
            user=request.user,
            category=Expense.Category.OTHER,
            description=f'{debt.name} payment',
            amount=amount,
            payment_method=serializer.validated_data['payment_method'],
            spent_on=paid_on,
            notes=f'Debt payment to {debt.lender or debt.name}.',
        )
        debt.current_balance -= amount
        debt.save(update_fields=['current_balance', 'updated_at'])
        DebtPayment.objects.create(debt=debt, expense=expense, amount=amount, paid_on=paid_on)
        transaction.on_commit(
            lambda: notify_for_record(request.user, 'expense', expense),
            robust=True,
        )
        debt_id = debt.pk

    debt = Debt.objects.prefetch_related('payments').get(pk=debt_id, user=request.user)
    return Response(DebtSerializer(debt).data, status=201)
