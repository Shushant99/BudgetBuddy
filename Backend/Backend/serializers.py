from decimal import Decimal
from uuid import uuid4

from django.contrib.auth import authenticate, get_user_model, password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from Backend.models import (
    Budget, Debt, DebtPayment, Expense, Income, LentMoney, LentMoneyRepayment, Profile,
    Investment, InvestmentTrade, LoginHistory, SavingsChallenge, SavingsChallengeWeek,
    SavingsContribution, SavingsGoal, Tag, UserSession,
)

User = get_user_model()


def resolve_tags(user, names):
    tags = []
    seen = set()
    for raw_name in names:
        name = ' '.join(raw_name.split())
        normalized_name = name.casefold()
        if normalized_name in seen:
            continue
        seen.add(normalized_name)
        tag, _ = Tag.objects.get_or_create(
            user=user,
            normalized_name=normalized_name,
            defaults={'name': name},
        )
        tags.append(tag)
    return tags


class TagNamesField(serializers.ListField):
    def __init__(self, **kwargs):
        kwargs.setdefault('child', serializers.CharField(max_length=32, trim_whitespace=True))
        kwargs.setdefault('required', False)
        kwargs.setdefault('max_length', 20)
        super().__init__(**kwargs)

    def to_representation(self, value):
        if hasattr(value, 'all'):
            value = value.all()
        return [item.name if isinstance(item, Tag) else str(item) for item in value]


class TaggedModelSerializer(serializers.ModelSerializer):
    tags = TagNamesField()

    @transaction.atomic
    def create(self, validated_data):
        tag_names = validated_data.pop('tags', [])
        instance = super().create(validated_data)
        if tag_names:
            instance.tags.set(resolve_tags(instance.user, tag_names))
        return instance

    @transaction.atomic
    def update(self, instance, validated_data):
        tag_names = validated_data.pop('tags', None)
        instance = super().update(instance, validated_data)
        if tag_names is not None:
            instance.tags.set(resolve_tags(instance.user, tag_names))
        return instance


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ('id', 'name')


class SignupSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError('An account with this email already exists.')
        return value

    def validate(self, data):
        user = User(email=data['email'], first_name=data['full_name'])
        try:
            password_validation.validate_password(data['password'], user)
        except DjangoValidationError as e:
            raise serializers.ValidationError({'password': list(e.messages)})
        return data

    def create(self, data):
        user = User.objects.create_user(
            username=uuid4().hex,
            email=data['email'],
            first_name=data['full_name'],
            password=data['password'],
        )
        Profile.objects.create(user=user)
        return user


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False)

    def validate(self, data):
        found = User.objects.filter(email__iexact=data['email']).first()
        username = found.get_username() if found else data['email']
        user = authenticate(username=username, password=data['password'])
        if user is None:
            raise serializers.ValidationError('Invalid email or password.')
        data['user'] = user
        return data


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, data):
        user = self.context['request'].user
        if not user.check_password(data['current_password']):
            raise serializers.ValidationError({
                'current_password': ['Current password is incorrect.'],
            })
        if data['new_password'] != data['confirm_password']:
            raise serializers.ValidationError({
                'confirm_password': ['New passwords do not match.'],
            })
        if data['new_password'] == data['current_password']:
            raise serializers.ValidationError({
                'new_password': ['New password must be different from the current password.'],
            })
        try:
            password_validation.validate_password(data['new_password'], user)
        except DjangoValidationError as error:
            raise serializers.ValidationError({'new_password': list(error.messages)})
        return data


class IncomeSerializer(TaggedModelSerializer):
    class Meta:
        model = Income
        fields = ('source', 'amount', 'received_on', 'notes', 'tags')


class ExpenseSerializer(TaggedModelSerializer):
    class Meta:
        model = Expense
        fields = ('category', 'description', 'amount', 'spent_on', 'notes', 'payment_method', 'tags')


class BudgetSerializer(serializers.ModelSerializer):
    class Meta:
        model = Budget
        fields = ('category', 'amount', 'start_date', 'end_date')

    def validate(self, data):
        if data['end_date'] < data['start_date']:
            raise serializers.ValidationError('End date must be on or after the start date.')
        if Budget.objects.filter(
            user=self.context['request'].user,
            category=data['category'],
            start_date=data['start_date'],
            end_date=data['end_date'],
        ).exists():
            raise serializers.ValidationError('You already have a budget for this category and date range.')
        return data


class SavingsGoalSerializer(serializers.ModelSerializer):
    remaining_amount = serializers.SerializerMethodField()
    percent = serializers.SerializerMethodField()

    class Meta:
        model = SavingsGoal
        fields = ('id', 'name', 'target_amount', 'current_amount', 'target_date',
                  'status', 'remaining_amount', 'percent')
        read_only_fields = ('id', 'status')

    def get_remaining_amount(self, obj):
        return obj.target_amount - obj.current_amount

    def get_percent(self, obj):
        return min(round(float(obj.current_amount / obj.target_amount * 100)), 100)

    def validate(self, data):
        if data.get('current_amount', 0) > data['target_amount']:
            raise serializers.ValidationError('Current amount cannot exceed the target amount.')
        return data


class ContributionSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('0.01'))
    tags = TagNamesField()


class ContributionUpdateSerializer(TaggedModelSerializer):
    class Meta:
        model = SavingsContribution
        fields = ('amount', 'contributed_on', 'tags')


class SavingsChallengeCreateSerializer(serializers.Serializer):
    goal_id = serializers.IntegerField(min_value=1)
    starting_amount = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal('0.01'),
    )
    start_date = serializers.DateField(required=False, default=timezone.localdate)


class SavingsChallengeWeekSerializer(serializers.ModelSerializer):
    contributed_on = serializers.DateField(source='contribution.contributed_on')

    class Meta:
        model = SavingsChallengeWeek
        fields = ('week_number', 'amount', 'contributed_on')


class SavingsChallengeSerializer(serializers.ModelSerializer):
    goal_id = serializers.IntegerField(read_only=True)
    goal_name = serializers.CharField(source='goal.name', read_only=True)
    target_amount = serializers.SerializerMethodField()
    saved_amount = serializers.SerializerMethodField()
    completed_weeks = serializers.SerializerMethodField()
    current_week = serializers.SerializerMethodField()
    progress_percent = serializers.SerializerMethodField()
    weeks = SavingsChallengeWeekSerializer(many=True, read_only=True)

    class Meta:
        model = SavingsChallenge
        fields = (
            'id', 'goal_id', 'goal_name', 'starting_amount', 'start_date',
            'target_amount', 'saved_amount', 'completed_weeks', 'current_week',
            'progress_percent', 'weeks',
        )

    def get_target_amount(self, obj):
        return obj.starting_amount * 1378

    def get_saved_amount(self, obj):
        return sum((week.amount for week in obj.weeks.all()), Decimal('0.00'))

    def get_completed_weeks(self, obj):
        return obj.weeks.count()

    def get_current_week(self, obj):
        days_since_start = (timezone.localdate() - obj.start_date).days
        if days_since_start < 0:
            return 0
        return min((days_since_start // 7) + 1, 52)

    def get_progress_percent(self, obj):
        return min(round(float(self.get_saved_amount(obj) / self.get_target_amount(obj) * 100)), 100)


class UserSessionSerializer(serializers.ModelSerializer):
    is_current = serializers.SerializerMethodField()

    class Meta:
        model = UserSession
        fields = ('id', 'created_at', 'last_used_at', 'ip_address', 'user_agent', 'is_current')

    def get_is_current(self, obj):
        return obj.pk == self.context['current_session_id']


class LoginHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = LoginHistory
        fields = ('id', 'created_at', 'ip_address', 'user_agent')


class DebtPaymentSerializer(serializers.ModelSerializer):
    expense_transaction_id = serializers.SerializerMethodField()

    class Meta:
        model = DebtPayment
        fields = ('id', 'amount', 'paid_on', 'expense_transaction_id')

    def get_expense_transaction_id(self, obj):
        return f'expense-{obj.expense_id}'


class DebtSerializer(serializers.ModelSerializer):
    payments = DebtPaymentSerializer(many=True, read_only=True)

    class Meta:
        model = Debt
        fields = (
            'id', 'name', 'lender', 'debt_type', 'original_amount', 'current_balance',
            'interest_rate', 'minimum_payment', 'due_date', 'payments', 'created_at', 'updated_at',
        )
        read_only_fields = ('id', 'payments', 'created_at', 'updated_at')


class DebtPaymentCreateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('0.01'))
    paid_on = serializers.DateField(required=False, default=timezone.localdate)
    payment_method = serializers.ChoiceField(
        choices=Expense.PaymentMethod.choices,
        default=Expense.PaymentMethod.UNSPECIFIED,
    )

    def validate_paid_on(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError('A debt payment date cannot be in the future.')
        return value


class LentMoneyRepaymentSerializer(serializers.ModelSerializer):
    income_transaction_id = serializers.SerializerMethodField()

    class Meta:
        model = LentMoneyRepayment
        fields = ('id', 'amount', 'received_on', 'income_transaction_id')

    def get_income_transaction_id(self, obj):
        return f'income-{obj.income_id}'


class LentMoneySerializer(serializers.ModelSerializer):
    repayments = LentMoneyRepaymentSerializer(many=True, read_only=True)
    disbursement_transaction_id = serializers.SerializerMethodField()

    class Meta:
        model = LentMoney
        fields = (
            'id', 'person_name', 'purpose', 'amount', 'outstanding_balance',
            'lent_on', 'due_date', 'disbursement_transaction_id', 'repayments',
            'created_at', 'updated_at',
        )
        read_only_fields = (
            'id', 'amount', 'outstanding_balance', 'lent_on',
            'disbursement_transaction_id', 'repayments', 'created_at', 'updated_at',
        )

    def get_disbursement_transaction_id(self, obj):
        return f'expense-{obj.disbursement_id}'


class LentMoneyCreateSerializer(serializers.Serializer):
    person_name = serializers.CharField(max_length=100)
    purpose = serializers.CharField(max_length=200, required=False, allow_blank=True)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('0.01'))
    lent_on = serializers.DateField(required=False, default=timezone.localdate)
    due_date = serializers.DateField(required=False, allow_null=True)
    payment_method = serializers.ChoiceField(
        choices=Expense.PaymentMethod.choices,
        default=Expense.PaymentMethod.UNSPECIFIED,
    )

    def validate_lent_on(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError('A loan date cannot be in the future.')
        return value


class LentMoneyUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = LentMoney
        fields = ('person_name', 'purpose', 'due_date')


class LentMoneyRepaymentCreateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('0.01'))
    received_on = serializers.DateField(required=False, default=timezone.localdate)
    payment_method = serializers.ChoiceField(
        choices=Expense.PaymentMethod.choices,
        default=Expense.PaymentMethod.UNSPECIFIED,
    )

    def validate_received_on(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError('A repayment date cannot be in the future.')
        return value


class InvestmentTradeSerializer(serializers.ModelSerializer):
    transaction_id = serializers.SerializerMethodField()

    class Meta:
        model = InvestmentTrade
        fields = (
            'id', 'side', 'units', 'unit_price', 'total_amount', 'traded_on',
            'realized_gain', 'transaction_id',
        )

    def get_transaction_id(self, obj):
        return f'expense-{obj.expense_id}' if obj.side == InvestmentTrade.Side.BUY else f'income-{obj.income_id}'


class InvestmentSerializer(serializers.ModelSerializer):
    market_value = serializers.SerializerMethodField()
    unrealized_gain = serializers.SerializerMethodField()
    trades = InvestmentTradeSerializer(many=True, read_only=True)

    class Meta:
        model = Investment
        fields = (
            'id', 'name', 'ticker', 'asset_type', 'held_units', 'cost_basis',
            'current_price', 'market_value', 'unrealized_gain', 'trades',
            'created_at', 'updated_at',
        )
        read_only_fields = (
            'id', 'held_units', 'cost_basis', 'market_value', 'unrealized_gain',
            'trades', 'created_at', 'updated_at',
        )

    def get_market_value(self, obj):
        return (Decimal(obj.held_units) * Decimal(obj.current_price)).quantize(Decimal('0.01'))

    def get_unrealized_gain(self, obj):
        return self.get_market_value(obj) - Decimal(obj.cost_basis)


class InvestmentTradeCreateSerializer(serializers.Serializer):
    side = serializers.ChoiceField(choices=InvestmentTrade.Side.choices)
    units = serializers.DecimalField(
        max_digits=20,
        decimal_places=8,
        min_value=Decimal('0.00000001'),
    )
    unit_price = serializers.DecimalField(
        max_digits=14,
        decimal_places=4,
        min_value=Decimal('0.0001'),
    )
    traded_on = serializers.DateField(required=False, default=timezone.localdate)
    payment_method = serializers.ChoiceField(
        choices=Expense.PaymentMethod.choices,
        default=Expense.PaymentMethod.UNSPECIFIED,
    )

    def validate_traded_on(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError('A trade date cannot be in the future.')
        return value


class TransactionFilterSerializer(serializers.Serializer):
    record_type = serializers.ChoiceField(choices=['all', 'income', 'expense', 'savings'], default='all')
    from_date = serializers.DateField(required=False)
    to_date = serializers.DateField(required=False)
    tag = serializers.CharField(max_length=32, required=False, allow_blank=True)
    search = serializers.CharField(max_length=100, required=False, allow_blank=True, trim_whitespace=True)

    def validate(self, data):
        if data.get('from_date') and data.get('to_date') and data['from_date'] > data['to_date']:
            raise serializers.ValidationError({'to_date': ['End date must be on or after the start date.']})
        return data


class TransactionBulkUpdateSerializer(serializers.Serializer):
    ids = serializers.ListField(
        child=serializers.RegexField(r'^(income|expense|savings)-[1-9]\d*$'),
        min_length=1,
        max_length=100,
    )
    category = serializers.ChoiceField(choices=Expense.Category.choices, required=False)
    payment_method = serializers.ChoiceField(choices=Expense.PaymentMethod.choices, required=False)
    tags = TagNamesField(required=False)

    def validate(self, data):
        if len(set(data['ids'])) != len(data['ids']):
            raise serializers.ValidationError({'ids': ['Transaction IDs must be unique.']})
        if not any(field in data for field in ('category', 'payment_method', 'tags')):
            raise serializers.ValidationError({'detail': ['Choose at least one field to update.']})
        return data


class TransactionImportRowSerializer(serializers.Serializer):
    record_type = serializers.ChoiceField(choices=['income', 'expense'])
    date = serializers.DateField()
    description = serializers.CharField(max_length=200, allow_blank=True)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('0.01'))
    category = serializers.ChoiceField(choices=Expense.Category.choices, default=Expense.Category.OTHER)
    payment_method = serializers.ChoiceField(
        choices=Expense.PaymentMethod.choices,
        default=Expense.PaymentMethod.UNSPECIFIED,
    )
    notes = serializers.CharField(required=False, allow_blank=True, max_length=5000)
    tags = TagNamesField(default=list)

    def validate(self, data):
        if data['record_type'] == 'income' and len(data['description']) > 100:
            raise serializers.ValidationError({
                'description': ['Income source must be 100 characters or fewer.'],
            })
        return data


class TransactionImportRequestSerializer(serializers.Serializer):
    transactions = TransactionImportRowSerializer(many=True)
    allow_duplicates = serializers.BooleanField(default=False)

    def validate_transactions(self, value):
        if not value:
            raise serializers.ValidationError('Choose at least one transaction to import.')
        if len(value) > 1000:
            raise serializers.ValidationError('Import can contain at most 1,000 transactions.')
        return value