from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Profile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    phone_number = models.CharField(max_length=30, blank=True)
    date_of_birth = models.DateField(blank=True, null=True)
    preferred_currency = models.CharField(max_length=3, default='INR')
    is_premium = models.BooleanField(default=False)
    email_alerts = models.BooleanField(default=True)
    email_transactions = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Profile for {self.user}'


class UserSession(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='active_sessions',
    )
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(default=timezone.now)
    last_used_at = models.DateTimeField(default=timezone.now, blank=True, null=True)
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    user_agent = models.CharField(max_length=512, blank=True)

    class Meta:
        ordering = ['-last_used_at', '-id']

    def __str__(self):
        return f'Session for {self.user}'


class LoginHistory(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='login_history',
    )
    created_at = models.DateTimeField(default=timezone.now)
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    user_agent = models.CharField(max_length=512, blank=True)

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f'Login for {self.user} at {self.created_at}'


class PremiumUpgradeRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='premium_upgrade_requests',
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(blank=True, null=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='reviewed_premium_requests',
    )

    class Meta:
        ordering = ['-requested_at', '-id']
        constraints = [
            models.UniqueConstraint(
                fields=['user'],
                name='one_premium_request_per_user',
            ),
        ]

    def __str__(self):
        return f'Premium request from {self.user} ({self.get_status_display()})'


class Tag(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='transaction_tags',
    )
    name = models.CharField(max_length=32)
    normalized_name = models.CharField(max_length=32)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['normalized_name']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'normalized_name'],
                name='unique_transaction_tag_per_user',
            ),
        ]

    def __str__(self):
        return self.name


class Income(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='incomes',
    )
    tags = models.ManyToManyField(Tag, blank=True, related_name='incomes')
    source = models.CharField(max_length=100)
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    received_on = models.DateField()
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-received_on', '-id']
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name='income_amount_positive',
            ),
        ]

    def __str__(self):
        return f'{self.source}: {self.amount}'


class Expense(models.Model):
    class PaymentMethod(models.TextChoices):
        UNSPECIFIED = 'unspecified', 'Not specified'
        UPI = 'upi', 'UPI'
        CASH = 'cash', 'Cash'
        DEBIT = 'debit_card', 'Debit card'
        CREDIT = 'credit_card', 'Credit card'
        BANK = 'bank_transfer', 'Bank transfer'
        AUTO = 'auto_debit', 'Auto-debit'
        OTHER = 'other', 'Other'

    class Category(models.TextChoices):
        HOUSING = 'housing', 'Housing'
        FOOD = 'food', 'Food'
        TRANSPORT = 'transport', 'Transport'
        UTILITIES = 'utilities', 'Utilities'
        HEALTHCARE = 'healthcare', 'Healthcare'
        ENTERTAINMENT = 'entertainment', 'Entertainment'
        SHOPPING = 'shopping', 'Shopping'
        EDUCATION = 'education', 'Education'
        OTHER = 'other', 'Other'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='expenses',
    )
    tags = models.ManyToManyField(Tag, blank=True, related_name='expenses')
    category = models.CharField(max_length=20, choices=Category.choices)
    description = models.CharField(max_length=200, blank=True)
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    payment_method = models.CharField(max_length=20, choices=PaymentMethod.choices, default=PaymentMethod.UNSPECIFIED)
    spent_on = models.DateField()
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-spent_on', '-id']
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name='expense_amount_positive',
            ),
        ]

    def __str__(self):
        return f'{self.get_category_display()}: {self.amount}'


class Budget(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='budgets',
    )
    category = models.CharField(max_length=20, choices=Expense.Category.choices)
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    start_date = models.DateField()
    end_date = models.DateField()
    paid_expense = models.OneToOneField(
        Expense,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='paid_budget',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-start_date', 'category']
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name='budget_amount_positive',
            ),
            models.CheckConstraint(
                condition=Q(end_date__gte=models.F('start_date')),
                name='budget_end_on_or_after_start',
            ),
            models.UniqueConstraint(
                fields=['user', 'category', 'start_date', 'end_date'],
                name='unique_budget_category_period_per_user',
            ),
        ]

    def __str__(self):
        return f'{self.get_category_display()} budget: {self.amount}'


class SavingsGoal(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        PAUSED = 'paused', 'Paused'
        COMPLETED = 'completed', 'Completed'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='savings_goals',
    )
    name = models.CharField(max_length=100)
    target_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    current_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
    )
    target_date = models.DateField(blank=True, null=True)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['target_date', 'name']
        constraints = [
            models.CheckConstraint(
                condition=Q(target_amount__gt=0),
                name='savings_target_amount_positive',
            ),
            models.CheckConstraint(
                condition=Q(current_amount__gte=0),
                name='savings_current_amount_nonnegative',
            ),
        ]

    def __str__(self):
        return self.name


class SavingsContribution(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='savings_contributions',
    )
    goal = models.ForeignKey(
        SavingsGoal,
        on_delete=models.CASCADE,
        related_name='contributions',
    )
    tags = models.ManyToManyField(Tag, blank=True, related_name='savings_contributions')
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    contributed_on = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-contributed_on', '-id']
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name='savings_contribution_amount_positive',
            ),
        ]

    def __str__(self):
        return f'{self.amount} contributed to {self.goal}'


class SavingsChallenge(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='savings_challenges',
    )
    goal = models.OneToOneField(
        SavingsGoal,
        on_delete=models.CASCADE,
        related_name='savings_challenge',
    )
    starting_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    start_date = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-start_date', 'id']
        constraints = [
            models.CheckConstraint(
                condition=Q(starting_amount__gt=0),
                name='savings_challenge_start_positive',
            ),
        ]

    def __str__(self):
        return f'52-week challenge: {self.goal.name}'


class SavingsChallengeWeek(models.Model):
    challenge = models.ForeignKey(
        SavingsChallenge,
        on_delete=models.CASCADE,
        related_name='weeks',
    )
    week_number = models.PositiveSmallIntegerField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    contribution = models.OneToOneField(
        SavingsContribution,
        on_delete=models.CASCADE,
        related_name='challenge_week',
    )

    class Meta:
        ordering = ['week_number']
        constraints = [
            models.UniqueConstraint(
                fields=['challenge', 'week_number'],
                name='unique_savings_challenge_week',
            ),
            models.CheckConstraint(
                condition=Q(week_number__gte=1) & Q(week_number__lte=52),
                name='savings_challenge_week_range',
            ),
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name='savings_challenge_week_amount_positive',
            ),
        ]

    def __str__(self):
        return f'Week {self.week_number}: {self.challenge}'


class Notification(models.Model):
    class Kind(models.TextChoices):
        INCOME = 'income', 'Money in'
        EXPENSE = 'expense', 'Money out'
        BUDGET = 'budget', 'Budget'
        SAVINGS = 'savings', 'Savings'
        WARNING = 'warning', 'Warning'
        ACCOUNT = 'account', 'Account'
        GENERAL = 'general', 'General'

    class Level(models.TextChoices):
        INFO = 'info', 'Info'
        SUCCESS = 'success', 'Success'
        WARNING = 'warning', 'Warning'
        DANGER = 'danger', 'Danger'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.GENERAL)
    level = models.CharField(max_length=10, choices=Level.choices, default=Level.INFO)
    title = models.CharField(max_length=150)
    message = models.TextField()
    # Page in the app that the notification points to, e.g. /transactions
    link = models.CharField(max_length=100, blank=True)
    # Set on alerts that must only ever be sent once (e.g. "budget 5 is 80% used").
    dedupe_key = models.CharField(max_length=80, blank=True, null=True)
    is_read = models.BooleanField(default=False)
    # Deleted by the user. Rows with a dedupe_key are hidden rather than removed,
    # so the same alert is not raised again.
    is_dismissed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(blank=True, null=True)
    emailed_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'dedupe_key'],
                name='unique_notification_dedupe_key_per_user',
            ),
        ]

    def __str__(self):
        return self.title


class Report(models.Model):
    class ReportType(models.TextChoices):
        MONTHLY = 'monthly', 'Monthly'
        ANNUAL = 'annual', 'Annual'
        CUSTOM = 'custom', 'Custom'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='reports',
    )
    report_type = models.CharField(max_length=10, choices=ReportType.choices)
    start_date = models.DateField()
    end_date = models.DateField()
    data = models.JSONField(default=dict, blank=True)
    generated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-generated_at']
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__gte=models.F('start_date')),
                name='report_end_on_or_after_start',
            ),
        ]

    def __str__(self):
        return f'{self.get_report_type_display()} report for {self.user}'

    start_date = models.DateField()
    end_date = models.DateField()

    paid_expense = models.OneToOneField(
        Expense,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='paid_report',
    )
    created_at = models.DateTimeField(auto_now_add=True)

class RecurringPayment(models.Model):
    class Frequency(models.TextChoices):
        WEEKLY = 'weekly', 'Weekly'
        MONTHLY = 'monthly', 'Monthly'
        QUARTERLY = 'quarterly', 'Every 3 months'
        YEARLY = 'yearly', 'Yearly'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name='recurring_payments')
    name = models.CharField(max_length=120)
    category = models.CharField(max_length=20, choices=Expense.Category.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0.01)])
    payment_method = models.CharField(max_length=20, choices=Expense.PaymentMethod.choices, default='unspecified')
    frequency = models.CharField(max_length=12, choices=Frequency.choices)
    next_due = models.DateField()
    anchor_day = models.PositiveSmallIntegerField()
    last_paid_on = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['next_due', 'id']
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name='recurring_amount_positive'),
            models.CheckConstraint(condition=Q(anchor_day__gte=1, anchor_day__lte=31), name='recurring_anchor_valid'),
        ]


class Debt(models.Model):
    class DebtType(models.TextChoices):
        CREDIT_CARD = 'credit_card', 'Credit card'
        PERSONAL_LOAN = 'personal_loan', 'Personal loan'
        AUTO_LOAN = 'auto_loan', 'Auto loan'
        STUDENT_LOAN = 'student_loan', 'Student loan'
        MORTGAGE = 'mortgage', 'Mortgage'
        OTHER = 'other', 'Other'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='debts')
    name = models.CharField(max_length=100)
    lender = models.CharField(max_length=100, blank=True)
    debt_type = models.CharField(max_length=20, choices=DebtType.choices, default=DebtType.OTHER)
    original_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    current_balance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    interest_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        blank=True,
        null=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    minimum_payment = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        blank=True,
        null=True,
        validators=[MinValueValidator(0)],
    )
    due_date = models.DateField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name', 'id']
        constraints = [
            models.CheckConstraint(condition=Q(original_amount__gt=0), name='debt_original_amount_positive'),
            models.CheckConstraint(condition=Q(current_balance__gte=0), name='debt_current_balance_nonnegative'),
        ]

    def __str__(self):
        return f'{self.name}: {self.current_balance}'


class DebtPayment(models.Model):
    debt = models.ForeignKey(Debt, on_delete=models.CASCADE, related_name='payments')
    expense = models.OneToOneField(Expense, on_delete=models.CASCADE, related_name='debt_payment')
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    paid_on = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-paid_on', '-id']
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name='debt_payment_amount_positive'),
        ]


class LentMoney(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='lent_money')
    person_name = models.CharField(max_length=100)
    purpose = models.CharField(max_length=200, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0.01)])
    outstanding_balance = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    lent_on = models.DateField()
    due_date = models.DateField(blank=True, null=True)
    disbursement = models.OneToOneField(
        Expense,
        on_delete=models.CASCADE,
        related_name='lent_money_disbursement',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-lent_on', '-id']
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name='lent_money_amount_positive'),
            models.CheckConstraint(
                condition=Q(outstanding_balance__gte=0),
                name='lent_money_balance_nonnegative',
            ),
            models.CheckConstraint(
                condition=Q(outstanding_balance__lte=models.F('amount')),
                name='lent_money_balance_not_over_amount',
            ),
        ]

    def __str__(self):
        return f'{self.person_name}: {self.outstanding_balance} owed'


class LentMoneyRepayment(models.Model):
    lent_money = models.ForeignKey(LentMoney, on_delete=models.CASCADE, related_name='repayments')
    income = models.OneToOneField(
        Income,
        on_delete=models.CASCADE,
        related_name='lent_money_repayment',
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0.01)])
    received_on = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-received_on', '-id']
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name='lent_money_repayment_positive'),
        ]


class Investment(models.Model):
    class AssetType(models.TextChoices):
        STOCK = 'stock', 'Stock'
        MUTUAL_FUND = 'mutual_fund', 'Mutual fund'
        ETF = 'etf', 'ETF'
        BOND = 'bond', 'Bond'
        CRYPTO = 'crypto', 'Crypto'
        OTHER = 'other', 'Other'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='investments')
    name = models.CharField(max_length=100)
    ticker = models.CharField(max_length=20, blank=True)
    asset_type = models.CharField(max_length=20, choices=AssetType.choices, default=AssetType.OTHER)
    held_units = models.DecimalField(max_digits=20, decimal_places=8, default=0)
    cost_basis = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    current_price = models.DecimalField(
        max_digits=14,
        decimal_places=4,
        default=0,
        validators=[MinValueValidator(Decimal('0'))],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name', 'id']
        constraints = [
            models.CheckConstraint(condition=Q(held_units__gte=0), name='investment_units_nonnegative'),
            models.CheckConstraint(condition=Q(cost_basis__gte=0), name='investment_cost_basis_nonnegative'),
            models.CheckConstraint(condition=Q(current_price__gte=0), name='investment_price_nonnegative'),
        ]

    def __str__(self):
        return self.name


class InvestmentTrade(models.Model):
    class Side(models.TextChoices):
        BUY = 'buy', 'Buy'
        SELL = 'sell', 'Sell'

    investment = models.ForeignKey(Investment, on_delete=models.CASCADE, related_name='trades')
    side = models.CharField(max_length=4, choices=Side.choices)
    units = models.DecimalField(max_digits=20, decimal_places=8)
    unit_price = models.DecimalField(max_digits=14, decimal_places=4)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2)
    traded_on = models.DateField()
    expense = models.OneToOneField(
        Expense,
        on_delete=models.CASCADE,
        related_name='investment_trade',
        blank=True,
        null=True,
    )
    income = models.OneToOneField(
        Income,
        on_delete=models.CASCADE,
        related_name='investment_trade',
        blank=True,
        null=True,
    )
    realized_gain = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['traded_on', 'id']
        constraints = [
            models.CheckConstraint(condition=Q(units__gt=0), name='investment_trade_units_positive'),
            models.CheckConstraint(condition=Q(unit_price__gt=0), name='investment_trade_price_positive'),
            models.CheckConstraint(condition=Q(total_amount__gt=0), name='investment_trade_total_positive'),
            models.CheckConstraint(
                condition=(
                    Q(side='buy', expense__isnull=False, income__isnull=True)
                    | Q(side='sell', expense__isnull=True, income__isnull=False)
                ),
                name='investment_trade_transaction_matches_side',
            ),
        ]

    def __str__(self):
        return f'{self.get_side_display()} {self.units} {self.investment.name}'
