from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import F, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from Backend.notifications import (
    notify_budget_paid, notify_contribution, notify_for_record, notify_premium,
)

from Backend.auth_sessions import create_login_session
from Backend.premium_insights import premium_insights
from Backend.cash_flow_forecast import cash_flow_forecast
from Backend.investment_ledger import apply_ledger, calculate_ledger
from Backend.savings_challenge_ledger import remaining_challenge_amount
from Backend.models import (
    Budget, Debt, DebtPayment, Expense, Income, LentMoney, LentMoneyRepayment,
    Investment, InvestmentTrade, PremiumUpgradeRequest, Profile, SavingsChallenge, SavingsChallengeWeek,
    SavingsContribution, SavingsGoal, Tag,
)
from Backend.serializers import (
    BudgetSerializer, ContributionSerializer, ContributionUpdateSerializer, ExpenseSerializer, IncomeSerializer,
    LoginSerializer, PasswordChangeSerializer, SavingsGoalSerializer, SignupSerializer, TagSerializer,
    TransactionBulkUpdateSerializer, TransactionFilterSerializer, resolve_tags,
)


def user_payload(user):
    return {'id': user.id, 'name': user.first_name or 'there', 'email': user.email, 'is_staff': user.is_staff}


# ---------- auth ----------
@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def signup(request):
    serializer = SignupSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = serializer.save()
    key, _ = create_login_session(user, request)
    return Response({'token': key, 'user': user_payload(user)}, status=201)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def login_view(request):
    serializer = LoginSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = serializer.validated_data['user']
    key, _ = create_login_session(user, request)
    return Response({'token': key, 'user': user_payload(user)})


@api_view(['POST'])
def logout_view(request):
    request.auth.delete()
    return Response(status=204)


@api_view(['POST'])
def change_password(request):
    serializer = PasswordChangeSerializer(data=request.data, context={'request': request})
    serializer.is_valid(raise_exception=True)
    user = request.user
    user.set_password(serializer.validated_data['new_password'])
    user.save(update_fields=['password'])
    return Response({'detail': 'Password changed successfully.'})


# ---------- shared helper ----------
def transaction_search_amount(search):
    value = search.strip().replace(',', '')
    if value[:1] in ('$', '€', '£', '₹'):
        value = value[1:].strip()
    try:
        amount = Decimal(value)
    except InvalidOperation:
        return None
    if (
        not amount.is_finite()
        or amount < 0
        or amount > Decimal('9999999999.99')
    ):
        return None
    try:
        cents = amount.quantize(Decimal('0.01'))
    except InvalidOperation:
        return None
    return cents if amount == cents else None


def collect_transactions(user, record_type='all', from_date=None, to_date=None, limit=None, tag=None, search=None):
    search_amount = transaction_search_amount(search) if search else None

    def narrow(qs, field, search_fields=()):
        if from_date:
            qs = qs.filter(**{f'{field}__gte': from_date})
        if to_date:
            qs = qs.filter(**{f'{field}__lte': to_date})
        if tag:
            qs = qs.filter(tags__normalized_name=' '.join(tag.split()).casefold()).distinct()
        if search:
            search_query = Q()
            for search_field in search_fields:
                search_query |= Q(**{f'{search_field}__icontains': search})
            if search_amount is not None:
                search_query |= Q(amount=search_amount)
            qs = qs.filter(search_query).distinct()
        return qs[:limit] if limit else qs

    items = []
    if record_type in ('all', 'income'):
        items += [
            {'id': f'income-{i.id}', 'title': i.source, 'detail': 'Income',
             'date': i.received_on, 'amount': i.amount, 'kind': 'income',
             'description': i.source, 'notes': i.notes,
             'tags': [tag.name for tag in i.tags.all()]}
            for i in narrow(
                Income.objects.filter(user=user).prefetch_related('tags'),
                'received_on',
                ('source', 'tags__name'),
            )
        ]
    if record_type in ('all', 'expense'):
        items += [
            {'id': f'expense-{e.id}', 'title': e.description or e.get_category_display(),
             'detail': e.get_category_display() + (f' · {e.get_payment_method_display()}' if e.payment_method != 'unspecified' else ''),
             'date': e.spent_on, 'amount': e.amount, 'kind': 'expense',
             'description': e.description, 'category_key': e.category,
             'payment_method': e.payment_method, 'notes': e.notes,
             'tags': [tag.name for tag in e.tags.all()]}
            for e in narrow(
                Expense.objects.filter(user=user).prefetch_related('tags'),
                'spent_on',
                ('description', 'category', 'tags__name'),
            )
        ]
    if record_type in ('all', 'savings'):
        items += [
            {'id': f'savings-{c.id}', 'title': c.goal.name, 'detail': 'Savings contribution',
             'date': c.contributed_on, 'amount': c.amount, 'kind': 'savings',
             'goal_id': c.goal_id, 'goal_name': c.goal.name,
             'tags': [tag.name for tag in c.tags.all()]}
            for c in narrow(
                SavingsContribution.objects.filter(user=user).select_related('goal').prefetch_related('tags'),
                'contributed_on',
                ('goal__name', 'tags__name'),
            )
        ]
    items.sort(key=lambda t: t['date'], reverse=True)
    return items[:limit] if limit else items

# ---------- dashboard ----------
def net_before(user, day):
    """Income minus expenses minus savings contributions dated before `day`.

    This is the money left over from earlier months, which carries into the current month.
    """
    def total(model, field):
        return model.objects.filter(user=user, **{f'{field}__lt': day}).aggregate(t=Sum('amount'))['t'] or 0

    return total(Income, 'received_on') - total(Expense, 'spent_on') - total(SavingsContribution, 'contributed_on')


@api_view(['GET'])
def dashboard(request):
    user = request.user
    today = timezone.localdate()
    month_start = today.replace(day=1)
    profile, _ = Profile.objects.get_or_create(user=user)

    expenses = Expense.objects.filter(user=user, spent_on__gte=month_start, spent_on__lte=today)
    monthly_expenses = expenses.aggregate(t=Sum('amount'))['t'] or 0
    monthly_income = Income.objects.filter(
        user=user, received_on__gte=month_start, received_on__lte=today,
    ).aggregate(t=Sum('amount'))['t'] or 0
    monthly_savings = SavingsContribution.objects.filter(
        user=user, contributed_on__gte=month_start, contributed_on__lte=today,
    ).aggregate(t=Sum('amount'))['t'] or 0

    # Leftover from earlier months carries forward; savings already moved into goals stay in the goals.
    carried_over = net_before(user, month_start)
    total_saved = SavingsGoal.objects.filter(user=user).aggregate(t=Sum('current_amount'))['t'] or 0

    budget_rows = []
    for b in Budget.objects.filter(user=user, start_date__lte=today, end_date__gte=today):
        spent = Expense.objects.filter(
            user=user, category=b.category, spent_on__gte=b.start_date, spent_on__lte=today,
        ).aggregate(t=Sum('amount'))['t'] or 0
        budget_rows.append({
            'id': b.id, 'category': b.get_category_display(), 'amount': b.amount,
            'spent': spent, 'percent': min(round(float(spent / b.amount * 100)), 100),
            'paid': b.paid_expense_id is not None or spent >= b.amount,
            'can_undo': b.paid_expense_id is not None,
        })

    # Totals across ALL active budgets (the `budgets` list below is trimmed to 4 for display).
    budget_spent = sum((r['spent'] for r in budget_rows), 0)
    budgets_over = sum(1 for r in budget_rows if r['spent'] > r['amount'])

    # Where the money goes: everything available this month, split into spent / saved / reserved / free.
    reserved = {}
    for r in budget_rows:
        left = r['amount'] - r['spent']
        if left > 0:
            reserved[r['category']] = reserved.get(r['category'], 0) + left
    available = carried_over + monthly_income
    allocation = {
        'available': available,
        'spent': monthly_expenses,
        'saved': monthly_savings,
        'reserved': [{'label': k, 'amount': v} for k, v in sorted(reserved.items(), key=lambda kv: -kv[1])],
        'free': available - monthly_expenses - monthly_savings - sum(reserved.values(), 0),
    }

    category_spending = []
    if profile.is_premium:
        labels = dict(Expense.Category.choices)
        totals = list(expenses.values('category').annotate(total=Sum('amount')).order_by('-total')[:4])
        top = totals[0]['total'] if totals else 0
        category_spending = [
            {'label': labels[r['category']], 'amount': r['total'],
             'percent': round(float(r['total'] / top * 100)) if top else 0}
            for r in totals
        ]

    upgrade = PremiumUpgradeRequest.objects.filter(user=user).first()
    goals = SavingsGoal.objects.filter(user=user, status=SavingsGoal.Status.ACTIVE)[:3]
    monthly_balance = carried_over + monthly_income - monthly_expenses - monthly_savings

    return Response({
        'first_name': user.first_name,
        'is_premium': profile.is_premium,
        'upgrade_status': upgrade.status if upgrade else None,
        'monthly_income': monthly_income,
        'monthly_expenses': monthly_expenses,
        'monthly_savings': monthly_savings,
        'carried_over': carried_over,
        'monthly_balance': monthly_balance,
        'cash_flow_forecast': cash_flow_forecast(user, today, monthly_balance),
        'total_saved': total_saved,
        'budget_total': sum((r['amount'] for r in budget_rows), 0),
        'budget_spent': budget_spent,
        'budgets_over': budgets_over,
        'allocation': allocation,
        'budgets': budget_rows[:4],
        'budget_checklist':budget_rows,
        'goals': SavingsGoalSerializer(goals, many=True).data,
        'transactions': collect_transactions(user, limit=10),
        'category_spending': category_spending,
        'premium_insights': premium_insights(user, today, monthly_income, monthly_expenses, monthly_savings, available - monthly_expenses - monthly_savings) if profile.is_premium else None,
    })

# ---------- transactions ----------
@api_view(['GET'])
def transactions(request):
    filters = TransactionFilterSerializer(data=request.query_params)
    filters.is_valid(raise_exception=True)
    f = filters.validated_data
    items = collect_transactions(
        request.user,
        f['record_type'],
        f.get('from_date'),
        f.get('to_date'),
        tag=f.get('tag') or None,
        search=f.get('search') or None,
    )
    page = Paginator(items, 25).get_page(request.query_params.get('page'))
    return Response({
        'count': page.paginator.count,
        'page': page.number,
        'num_pages': page.paginator.num_pages,
        'results': list(page.object_list),
    })


@api_view(['PATCH'])
def transaction_bulk_update(request):
    serializer = TransactionBulkUpdateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    requested = {'income': [], 'expense': [], 'savings': []}
    for transaction_id in data['ids']:
        record_type, raw_id = transaction_id.split('-', 1)
        requested[record_type].append(int(raw_id))

    with transaction.atomic():
        records_by_type = {
            'income': list(Income.objects.select_for_update().filter(user=request.user, pk__in=requested['income'])),
            'expense': list(Expense.objects.select_for_update().filter(user=request.user, pk__in=requested['expense'])),
            'savings': list(SavingsContribution.objects.select_for_update().filter(user=request.user, pk__in=requested['savings'])),
        }
        records = [record for group in records_by_type.values() for record in group]
        if len(records) != len(data['ids']):
            return Response({'detail': 'One or more transactions were not found.'}, status=404)

        tags = resolve_tags(request.user, data['tags']) if 'tags' in data else None
        for record in records:
            if isinstance(record, Expense):
                changed_fields = []
                for field in ('category', 'payment_method'):
                    if field in data and getattr(record, field) != data[field]:
                        setattr(record, field, data[field])
                        changed_fields.append(field)
                if changed_fields:
                    record.save(update_fields=changed_fields)
            if tags is not None:
                record.tags.set(tags)

    return Response({
        'updated_count': len(records),
        'expense_count': len(records_by_type['expense']),
    })


@api_view(['PATCH', 'DELETE'])
def transaction_detail(request, transaction_id):
    try:
        record_type, raw_id = transaction_id.split('-', 1)
        record_id = int(raw_id)
        if record_id < 1:
            raise ValueError
    except ValueError:
        return Response({'detail': 'Transaction not found.'}, status=404)

    user = request.user
    if record_type == 'income':
        with transaction.atomic():
            record = get_object_or_404(
                Income.objects.select_for_update(),
                pk=record_id,
                user=user,
            )
            repayment = LentMoneyRepayment.objects.select_for_update().filter(income=record).first()
            investment_trade = InvestmentTrade.objects.select_for_update().filter(income=record).first()
            if request.method == 'DELETE':
                if repayment:
                    lent_money = get_object_or_404(
                        LentMoney.objects.select_for_update(),
                        pk=repayment.lent_money_id,
                        user=user,
                    )
                    lent_money.outstanding_balance += repayment.amount
                    lent_money.save(update_fields=['outstanding_balance', 'updated_at'])
                    repayment.delete()
                if investment_trade:
                    investment = get_object_or_404(
                        Investment.objects.select_for_update(),
                        pk=investment_trade.investment_id,
                        user=user,
                    )
                    trades = list(InvestmentTrade.objects.select_for_update().filter(investment=investment))
                    ledger = calculate_ledger(trades, exclude_id=investment_trade.pk)
                    if ledger is None:
                        return Response(
                            {'detail': 'This sale cannot be removed because later trades rely on it.'},
                            status=409,
                        )
                    investment_trade.delete()
                    record.delete()
                    apply_ledger(investment, ledger)
                    return Response(status=204)
                record.delete()
                return Response(status=204)

            serializer = IncomeSerializer(record, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            if repayment:
                new_date = serializer.validated_data.get('received_on', record.received_on)
                if new_date > timezone.localdate():
                    return Response(
                        {'received_on': ['A loan repayment date cannot be in the future.']},
                        status=400,
                    )
                new_amount = serializer.validated_data.get('amount', record.amount)
                if new_amount != record.amount:
                    lent_money = get_object_or_404(
                        LentMoney.objects.select_for_update(),
                        pk=repayment.lent_money_id,
                        user=user,
                    )
                    new_balance = lent_money.outstanding_balance - (new_amount - record.amount)
                    if new_balance < 0:
                        return Response(
                            {'amount': ['Updated repayment cannot exceed the remaining loan balance.']},
                            status=400,
                        )
                    lent_money.outstanding_balance = new_balance
                    lent_money.save(update_fields=['outstanding_balance', 'updated_at'])
                    repayment.amount = new_amount
                repayment_fields = []
                if new_date != repayment.received_on:
                    repayment.received_on = new_date
                    repayment_fields.append('received_on')
                if new_amount != record.amount:
                    repayment_fields.append('amount')
                if repayment_fields:
                    repayment.save(update_fields=repayment_fields)
            if investment_trade:
                new_date = serializer.validated_data.get('received_on', record.received_on)
                if new_date > timezone.localdate():
                    return Response(
                        {'received_on': ['An investment sale date cannot be in the future.']},
                        status=400,
                    )
                new_amount = serializer.validated_data.get('amount', record.amount)
                investment = get_object_or_404(
                    Investment.objects.select_for_update(),
                    pk=investment_trade.investment_id,
                    user=user,
                )
                trades = list(InvestmentTrade.objects.select_for_update().filter(investment=investment))
                price = (new_amount / investment_trade.units).quantize(
                    Decimal('0.0001'),
                    rounding=ROUND_HALF_UP,
                )
                if price <= 0:
                    return Response(
                        {'amount': ['Updated sale total is too small for the recorded unit precision.']},
                        status=400,
                    )
                ledger = calculate_ledger(
                    trades,
                    overrides={
                        investment_trade.pk: {'total_amount': new_amount, 'traded_on': new_date},
                    },
                )
                if ledger is None:
                    return Response(
                        {'received_on': ['This sale date would make the trade history inconsistent.']},
                        status=400,
                    )
                investment_trade.total_amount = new_amount
                investment_trade.unit_price = price
                investment_trade.traded_on = new_date
                apply_ledger(investment, ledger)
                investment_trade.save(update_fields=['total_amount', 'unit_price', 'traded_on'])
            serializer.save()
        return Response({'detail': 'Income transaction updated.'})

    if record_type == 'expense':
        with transaction.atomic():
            record = get_object_or_404(
                Expense.objects.select_for_update(),
                pk=record_id,
                user=user,
            )
            payment = DebtPayment.objects.select_for_update().filter(expense=record).first()
            lent_money = LentMoney.objects.select_for_update().filter(disbursement=record).first()
            investment_trade = InvestmentTrade.objects.select_for_update().filter(expense=record).first()
            if request.method == 'DELETE':
                if payment:
                    debt = get_object_or_404(
                        Debt.objects.select_for_update(),
                        pk=payment.debt_id,
                        user=user,
                    )
                    debt.current_balance += payment.amount
                    debt.save(update_fields=['current_balance', 'updated_at'])
                    payment.delete()
                if lent_money:
                    if lent_money.repayments.exists():
                        return Response(
                            {'detail': 'A loan disbursement with repayment history cannot be deleted.'},
                            status=409,
                        )
                    lent_money.delete()
                if investment_trade:
                    investment = get_object_or_404(
                        Investment.objects.select_for_update(),
                        pk=investment_trade.investment_id,
                        user=user,
                    )
                    trades = list(InvestmentTrade.objects.select_for_update().filter(investment=investment))
                    ledger = calculate_ledger(trades, exclude_id=investment_trade.pk)
                    if ledger is None:
                        return Response(
                            {'detail': 'This purchase cannot be removed because later trades rely on it.'},
                            status=409,
                        )
                    investment_trade.delete()
                    record.delete()
                    apply_ledger(investment, ledger)
                    return Response(status=204)
                record.delete()
                return Response(status=204)

            serializer = ExpenseSerializer(record, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            if payment:
                new_date = serializer.validated_data.get('spent_on', record.spent_on)
                if new_date > timezone.localdate():
                    return Response(
                        {'spent_on': ['A debt payment date cannot be in the future.']},
                        status=400,
                    )
                new_amount = serializer.validated_data.get('amount', record.amount)
                if new_amount != record.amount:
                    debt = get_object_or_404(
                        Debt.objects.select_for_update(),
                        pk=payment.debt_id,
                        user=user,
                    )
                    new_balance = debt.current_balance - (new_amount - record.amount)
                    if new_balance < 0:
                        return Response(
                            {'amount': ['Updated payment cannot exceed the remaining debt balance.']},
                            status=400,
                        )
                    debt.current_balance = new_balance
                    debt.save(update_fields=['current_balance', 'updated_at'])
                    payment.amount = new_amount
                payment_fields = []
                if new_date != payment.paid_on:
                    payment.paid_on = new_date
                    payment_fields.append('paid_on')
                if new_amount != record.amount:
                    payment_fields.append('amount')
                if payment_fields:
                    payment.save(update_fields=payment_fields)
            elif lent_money:
                new_date = serializer.validated_data.get('spent_on', record.spent_on)
                if new_date > timezone.localdate():
                    return Response(
                        {'spent_on': ['A loan date cannot be in the future.']},
                        status=400,
                    )
                new_amount = serializer.validated_data.get('amount', record.amount)
                if new_amount != record.amount:
                    new_balance = lent_money.outstanding_balance + (new_amount - record.amount)
                    if new_balance < 0:
                        return Response(
                            {'amount': ['Updated loan amount cannot be less than the amount already repaid.']},
                            status=400,
                        )
                    lent_money.amount = new_amount
                    lent_money.outstanding_balance = new_balance
                if new_date != lent_money.lent_on:
                    lent_money.lent_on = new_date
                if new_amount != record.amount or new_date != record.spent_on:
                    lent_money.save(
                        update_fields=['amount', 'outstanding_balance', 'lent_on', 'updated_at'],
                    )
            elif investment_trade:
                new_date = serializer.validated_data.get('spent_on', record.spent_on)
                if new_date > timezone.localdate():
                    return Response(
                        {'spent_on': ['An investment purchase date cannot be in the future.']},
                        status=400,
                    )
                new_amount = serializer.validated_data.get('amount', record.amount)
                investment = get_object_or_404(
                    Investment.objects.select_for_update(),
                    pk=investment_trade.investment_id,
                    user=user,
                )
                trades = list(InvestmentTrade.objects.select_for_update().filter(investment=investment))
                price = (new_amount / investment_trade.units).quantize(
                    Decimal('0.0001'),
                    rounding=ROUND_HALF_UP,
                )
                if price <= 0:
                    return Response(
                        {'amount': ['Updated purchase total is too small for the recorded unit precision.']},
                        status=400,
                    )
                ledger = calculate_ledger(
                    trades,
                    overrides={
                        investment_trade.pk: {'total_amount': new_amount, 'traded_on': new_date},
                    },
                )
                if ledger is None:
                    return Response(
                        {'spent_on': ['This purchase date would make the trade history inconsistent.']},
                        status=400,
                    )
                investment_trade.total_amount = new_amount
                investment_trade.unit_price = price
                investment_trade.traded_on = new_date
                apply_ledger(investment, ledger)
                investment_trade.save(update_fields=['total_amount', 'unit_price', 'traded_on'])
            serializer.save()
        return Response({'detail': 'Expense transaction updated.'})

    if record_type == 'savings':
        with transaction.atomic():
            record = get_object_or_404(
                SavingsContribution.objects.select_for_update(),
                pk=record_id,
                user=user,
            )
            goal = get_object_or_404(
                SavingsGoal.objects.select_for_update(),
                pk=record.goal_id,
                user=user,
            )
            challenge_week = SavingsChallengeWeek.objects.select_for_update().filter(
                contribution=record,
            ).select_related('challenge').first()

            if request.method == 'DELETE':
                new_total = goal.current_amount - record.amount
                if new_total < 0:
                    return Response(
                        {'detail': 'Cannot delete this contribution because the goal balance is inconsistent.'},
                        status=409,
                    )
                record.delete()
            else:
                serializer = ContributionUpdateSerializer(record, data=request.data, partial=True)
                serializer.is_valid(raise_exception=True)
                new_amount = serializer.validated_data.get('amount', record.amount)
                if challenge_week and new_amount != challenge_week.amount:
                    return Response(
                        {'amount': ['A challenge contribution must match its scheduled weekly amount.']},
                        status=400,
                    )
                new_total = goal.current_amount - record.amount + new_amount
                if new_total < 0:
                    return Response(
                        {'detail': 'Cannot update this contribution because the goal balance is inconsistent.'},
                        status=409,
                    )
                if new_total > goal.target_amount:
                    return Response(
                        {'amount': [f'Contribution would exceed the goal target by ₹{new_total - goal.target_amount:.2f}.']},
                        status=400,
                    )
                challenge = SavingsChallenge.objects.filter(goal=goal).first()
                if challenge and not challenge_week:
                    reserved = remaining_challenge_amount(challenge)
                    if new_total + reserved > goal.target_amount:
                        return Response(
                            {'amount': ['This goal reserves enough balance to finish its active savings challenge.']},
                            status=400,
                        )
                serializer.save()

            goal.current_amount = new_total
            if new_total >= goal.target_amount:
                goal.status = SavingsGoal.Status.COMPLETED
            elif goal.status == SavingsGoal.Status.COMPLETED:
                goal.status = SavingsGoal.Status.ACTIVE
            goal.save(update_fields=['current_amount', 'status', 'updated_at'])
        if request.method == 'DELETE':
            return Response(status=204)
        return Response({'detail': 'Savings contribution updated.'})

    return Response({'detail': 'Transaction not found.'}, status=404)


# ---------- add record ----------
RECORD_SERIALIZERS = {
    'income': IncomeSerializer,
    'expense': ExpenseSerializer,
    'budget': BudgetSerializer,
    'goal': SavingsGoalSerializer,
}


@api_view(['POST'])
def add_record(request):
    serializer_class = RECORD_SERIALIZERS.get(request.data.get('record_type'))
    if serializer_class is None:
        return Response({'record_type': ['Choose a valid record type.']}, status=400)
    serializer = serializer_class(data=request.data, context={'request': request})
    serializer.is_valid(raise_exception=True)
    record = serializer.save(user=request.user)
    notify_for_record(request.user, request.data.get('record_type'), record)
    return Response(serializer.data, status=201)


@api_view(['GET'])
def tags(request):
    user_tags = Tag.objects.filter(user=request.user).filter(
        Q(incomes__isnull=False) |
        Q(expenses__isnull=False) |
        Q(savings_contributions__isnull=False)
    ).distinct()
    return Response(TagSerializer(user_tags, many=True).data)


# ---------- savings goals ----------
@api_view(['GET'])
def savings_goals(request):
    goals = SavingsGoal.objects.filter(user=request.user)
    return Response(SavingsGoalSerializer(goals, many=True).data)


@api_view(['POST'])
def contribute(request, goal_id):
    serializer = ContributionSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    amount = serializer.validated_data['amount']
    tag_names = serializer.validated_data.get('tags', [])

    with transaction.atomic():
        goal = get_object_or_404(
            SavingsGoal.objects.select_for_update(),
            pk=goal_id, user=request.user, status=SavingsGoal.Status.ACTIVE,
        )
        challenge = SavingsChallenge.objects.filter(goal=goal).first()
        if challenge and challenge.weeks.count() < 52:
            return Response(
                {'detail': 'Record this deposit through the active 52-week challenge.'},
                status=409,
            )
        remaining = goal.target_amount - goal.current_amount
        if amount > remaining:
            return Response({'amount': [f'Cannot exceed the remaining ₹{remaining:.2f}.']}, status=400)

        contribution = SavingsContribution.objects.create(
            user=request.user, goal=goal, amount=amount, contributed_on=timezone.localdate(),
        )
        contribution.tags.set(resolve_tags(request.user, tag_names))
        goal.current_amount = F('current_amount') + amount
        fields = ['current_amount', 'updated_at']
        if amount == remaining:
            goal.status = SavingsGoal.Status.COMPLETED
            fields.append('status')
        goal.save(update_fields=fields)
        goal.refresh_from_db()
        notify_contribution(request.user, goal, amount)
    return Response({'detail': f'₹{amount:.2f} added to {goal.name}.'})


@api_view(['POST'])
def toggle_budget_paid(request, budget_id):
    """Tick a budget as paid (records the unspent amount as an expense today) or undo that."""
    today = timezone.localdate()
    with transaction.atomic():
        budget = get_object_or_404(Budget.objects.select_for_update(), pk=budget_id, user=request.user)
        label = budget.get_category_display()

        if budget.paid_expense_id:
            budget.paid_expense.delete()  # the link is cleared automatically (SET_NULL)
            return Response({'detail': f'{label} budget marked as not paid.', 'paid': False})

        if not budget.start_date <= today <= budget.end_date:
            return Response({'detail': 'This budget is not active right now.'}, status=400)

        spent = Expense.objects.filter(
            user=request.user, category=budget.category,
            spent_on__gte=budget.start_date, spent_on__lte=today,
        ).aggregate(t=Sum('amount'))['t'] or 0
        remaining = budget.amount - spent
        if remaining <= 0:
            return Response({'detail': f'Your {label} budget is already covered by your expenses.'}, status=400)

        budget.paid_expense = Expense.objects.create(
            user=request.user, category=budget.category, amount=remaining,
            description=f'{label} budget paid', spent_on=today,
        )
        budget.save(update_fields=['paid_expense', 'updated_at'])

        notify_budget_paid(request.user, budget, remaining)
    return Response({'detail': f'{label} budget marked as paid (₹{remaining:.2f}).', 'paid': True})

# ---------- premium ----------
@api_view(['POST'])
def request_premium(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    if profile.is_premium:
        return Response({'detail': 'Your account already has Premium access.'})

    pending_msg = 'You already have a Premium upgrade request awaiting review.'
    existing = PremiumUpgradeRequest.objects.filter(user=request.user).first()
    if existing and existing.status == PremiumUpgradeRequest.Status.PENDING:
        return Response({'detail': pending_msg})

    if existing:
        existing.status = PremiumUpgradeRequest.Status.PENDING
        existing.requested_at = timezone.now()
        existing.reviewed_at = None
        existing.reviewed_by = None
        existing.save(update_fields=('status', 'requested_at', 'reviewed_at', 'reviewed_by'))
    else:
        try:
            with transaction.atomic():
                PremiumUpgradeRequest.objects.create(user=request.user)
        except IntegrityError:
            return Response({'detail': pending_msg})

    notify_premium(request.user, PremiumUpgradeRequest.Status.PENDING)
    return Response({'detail': 'Your Premium upgrade request was sent to an administrator.'}, status=201)