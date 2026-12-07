from datetime import timedelta
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response
from Backend.models import Expense, RecurringPayment
from Backend.notifications import notify_for_record
from Backend.recurrence import next_occurrence


class RecurringSerializer(serializers.ModelSerializer):
    frequency_label = serializers.CharField(source='get_frequency_display', read_only=True)
    method_label = serializers.CharField(source='get_payment_method_display', read_only=True)
    category_label = serializers.CharField(source='get_category_display', read_only=True)

    class Meta:
        model = RecurringPayment
        fields = ('id', 'name', 'category', 'amount', 'frequency', 'payment_method', 'next_due', 'last_paid_on', 'frequency_label', 'method_label', 'category_label')
        read_only_fields = ('id', 'last_paid_on')

    def validate_next_due(self, value):
        today = timezone.localdate()
        if value < today or value > today + timedelta(days=3653):
            raise serializers.ValidationError('Choose a date from today through the next ten years.')
        return value

    def create(self, validated_data):
        return super().create({**validated_data, 'anchor_day': validated_data['next_due'].day})


class PaySerializer(serializers.Serializer):
    expected_due = serializers.DateField()


@api_view(['GET', 'POST'])
def recurring_list(request):
    if request.method == 'GET':
        items = RecurringPayment.objects.filter(user=request.user)
        return Response({'today': timezone.localdate(), 'results': RecurringSerializer(items, many=True).data})
    serializer = RecurringSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    serializer.save(user=request.user)
    return Response(serializer.data, status=201)


@api_view(['DELETE'])
def recurring_detail(request, payment_id):
    with transaction.atomic():
        item = get_object_or_404(RecurringPayment.objects.select_for_update(), user=request.user, pk=payment_id)
        item.delete()
    return Response(status=204)


@api_view(['POST'])
def recurring_pay(request, payment_id):
    """Record exactly one due occurrence. A stale/retried request cannot pay the next cycle."""
    serializer = PaySerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    today = timezone.localdate()
    with transaction.atomic():
        item = get_object_or_404(RecurringPayment.objects.select_for_update(), user=request.user, pk=payment_id)
        if item.next_due != serializer.validated_data['expected_due']:
            return Response({'detail': 'This payment has changed. Refresh and review the next due date.'}, status=409)
        if item.next_due > today:
            return Response({'detail': 'This payment is not due yet.'}, status=400)
        expense = Expense.objects.create(user=request.user, category=item.category, description=item.name,
                                         amount=item.amount, payment_method=item.payment_method, spent_on=today,
                                         notes=f'Recurring payment due {item.next_due.isoformat()}')
        item.last_paid_on = today
        item.next_due = next_occurrence(item.next_due, item.frequency, item.anchor_day)
        item.save(update_fields=['last_paid_on', 'next_due'])
        transaction.on_commit(lambda: notify_for_record(request.user, 'expense', expense), robust=True)
    return Response(RecurringSerializer(item).data)
