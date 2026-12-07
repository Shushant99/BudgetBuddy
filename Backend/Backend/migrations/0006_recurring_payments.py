from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import migrations, models
import django.db.models.deletion

METHODS = [('unspecified', 'Not specified'), ('upi', 'UPI'), ('cash', 'Cash'), ('debit_card', 'Debit card'), ('credit_card', 'Credit card'), ('bank_transfer', 'Bank transfer'), ('auto_debit', 'Auto-debit'), ('other', 'Other')]
CATEGORIES = [('housing', 'Housing'), ('food', 'Food'), ('transport', 'Transport'), ('utilities', 'Utilities'), ('healthcare', 'Healthcare'), ('entertainment', 'Entertainment'), ('shopping', 'Shopping'), ('education', 'Education'), ('other', 'Other')]


class Migration(migrations.Migration):
    dependencies = [('budgetbuddy', '0005_notification_emailed_at_profile_email_alerts_and_more'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.AddField(model_name='expense', name='payment_method', field=models.CharField(choices=METHODS, default='unspecified', max_length=20)),
        migrations.CreateModel(
            name='RecurringPayment',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=120)),
                ('category', models.CharField(choices=CATEGORIES, max_length=20)),
                ('amount', models.DecimalField(decimal_places=2, max_digits=12, validators=[MinValueValidator(0.01)])),
                ('payment_method', models.CharField(choices=METHODS, default='unspecified', max_length=20)),
                ('frequency', models.CharField(choices=[('weekly', 'Weekly'), ('monthly', 'Monthly'), ('quarterly', 'Every 3 months'), ('yearly', 'Yearly')], max_length=12)),
                ('next_due', models.DateField()),
                ('anchor_day', models.PositiveSmallIntegerField()),
                ('last_paid_on', models.DateField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='recurring_payments', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['next_due', 'id'], 'constraints': [models.CheckConstraint(condition=models.Q(amount__gt=0), name='recurring_amount_positive'), models.CheckConstraint(condition=models.Q(anchor_day__gte=1, anchor_day__lte=31), name='recurring_anchor_valid')]},
        ),
    ]
