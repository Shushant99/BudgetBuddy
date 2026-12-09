from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from Backend.models import Expense, Income, Investment, InvestmentTrade


class InvestmentTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='investor')
        self.other_user = get_user_model().objects.create_user(username='other-investor')
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.today = timezone.localdate()

    def create_investment(self, **payload):
        response = self.client.post(
            '/api/investments/',
            {'name': 'Example Fund', 'ticker': 'EXF', 'asset_type': 'mutual_fund', **payload},
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.data)
        return response.data['id']

    def trade(self, investment_id, side, units, price):
        return self.client.post(
            f'/api/investments/{investment_id}/trades/',
            {
                'side': side,
                'units': str(units),
                'unit_price': str(price),
                'traded_on': self.today.isoformat(),
            },
            format='json',
        )

    def test_buys_and_sales_update_holdings_and_cashflow_transactions(self):
        investment_id = self.create_investment()
        self.assertEqual(self.trade(investment_id, 'buy', '2', '10.00').status_code, 201)
        self.assertEqual(self.trade(investment_id, 'buy', '2', '20.00').status_code, 201)

        sale = self.trade(investment_id, 'sell', '1', '25.00')
        self.assertEqual(sale.status_code, 201, sale.data)
        self.assertEqual(Decimal(str(sale.data['held_units'])), Decimal('3.00000000'))
        self.assertEqual(Decimal(str(sale.data['cost_basis'])), Decimal('45.00'))
        self.assertEqual(Decimal(str(sale.data['market_value'])), Decimal('75.00'))
        self.assertEqual(Decimal(str(sale.data['unrealized_gain'])), Decimal('30.00'))
        self.assertEqual(Decimal(str(sale.data['trades'][-1]['realized_gain'])), Decimal('10.00'))
        self.assertEqual(Expense.objects.filter(user=self.user).count(), 2)
        self.assertEqual(Income.objects.filter(user=self.user).count(), 1)

        too_many = self.trade(investment_id, 'sell', '4', '25.00')
        self.assertEqual(too_many.status_code, 400)
        self.assertEqual(InvestmentTrade.objects.filter(investment_id=investment_id).count(), 3)

    def test_trade_transaction_edits_and_deletes_rebuild_cost_basis(self):
        investment_id = self.create_investment()
        self.trade(investment_id, 'buy', '2', '10.00')
        self.trade(investment_id, 'buy', '2', '20.00')
        sale = self.trade(investment_id, 'sell', '1', '30.00')
        income_id = sale.data['trades'][-1]['transaction_id']
        sale_trade = InvestmentTrade.objects.get(investment_id=investment_id, side=InvestmentTrade.Side.SELL)
        buy = InvestmentTrade.objects.filter(
            investment_id=investment_id,
            side=InvestmentTrade.Side.BUY,
        ).first()

        update = self.client.patch(
            f'/api/transactions/expense-{buy.expense_id}/',
            {'amount': '30.00'},
            format='json',
        )
        self.assertEqual(update.status_code, 200, update.data)
        investment = Investment.objects.get(pk=investment_id)
        sale_trade.refresh_from_db()
        self.assertEqual(investment.cost_basis, Decimal('52.50'))
        self.assertEqual(sale_trade.realized_gain, Decimal('12.50'))

        deleted_sale = self.client.delete(f'/api/transactions/{income_id}/')
        self.assertEqual(deleted_sale.status_code, 204)
        investment.refresh_from_db()
        self.assertEqual(investment.held_units, Decimal('4.00000000'))
        self.assertEqual(investment.cost_basis, Decimal('70.00'))
        self.assertFalse(Income.objects.filter(user=self.user).exists())

    def test_deleting_a_purchase_that_invalidates_later_sales_is_rejected(self):
        investment_id = self.create_investment()
        self.trade(investment_id, 'buy', '2', '10.00')
        self.trade(investment_id, 'buy', '2', '20.00')
        self.trade(investment_id, 'sell', '3', '25.00')
        first_purchase = InvestmentTrade.objects.filter(
            investment_id=investment_id,
            side=InvestmentTrade.Side.BUY,
        ).first()

        response = self.client.delete(f'/api/transactions/expense-{first_purchase.expense_id}/')

        self.assertEqual(response.status_code, 409)
        self.assertTrue(Expense.objects.filter(pk=first_purchase.expense_id).exists())
        self.assertEqual(Investment.objects.get(pk=investment_id).held_units, Decimal('1.00000000'))

    def test_investments_are_user_scoped_and_market_price_can_be_updated(self):
        investment_id = self.create_investment()
        other = Investment.objects.create(
            user=self.other_user,
            name='Private stock',
            held_units='1',
            cost_basis='10',
            current_price='10',
        )

        self.assertEqual(self.client.get(f'/api/investments/{other.pk}/').status_code, 404)
        self.assertEqual(self.client.delete(f'/api/investments/{other.pk}/').status_code, 404)
        self.trade(investment_id, 'buy', '2', '10.00')
        updated = self.client.patch(
            f'/api/investments/{investment_id}/',
            {'current_price': '12.50'},
            format='json',
        )
        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertEqual(Decimal(str(updated.data['market_value'])), Decimal('25.00'))

    def test_negative_market_price_is_rejected(self):
        response = self.client.post(
            '/api/investments/',
            {'name': 'Invalid Fund', 'current_price': '-0.01'},
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Investment.objects.filter(user=self.user).count(), 0)
