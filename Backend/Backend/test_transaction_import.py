import csv
import io

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from Backend.models import Expense, Income


class TransactionImportTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='csv-import-user',
            password='strong-test-password',
        )
        self.other_user = get_user_model().objects.create_user(
            username='other-csv-user',
            password='strong-test-password',
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def upload(self, content, filename='transactions.csv'):
        return SimpleUploadedFile(filename, content.encode('utf-8'), content_type='text/csv')

    def test_preview_normalizes_rows_and_reports_invalid_and_duplicate_rows(self):
        content = (
            'Date,Description,Amount,Type,Category,Payment Method\n'
            '2026-10-01,Salary,2500.00,Credit,,\n'
            '01/10/2026,Groceries,-50.25,Expense,food,upi\n'
            'not-a-date,Invalid row,10,Income,,\n'
            '2026-10-01,Salary,2500.00,Credit,,\n'
        )
        response = self.client.post(
            '/api/transactions/import/preview/',
            {'file': self.upload(content)},
            format='multipart',
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['valid_count'], 2)
        self.assertEqual(response.data['invalid_count'], 2)
        self.assertEqual(response.data['transactions'][0]['record_type'], 'income')
        self.assertEqual(response.data['transactions'][1]['record_type'], 'expense')
        self.assertEqual(response.data['transactions'][1]['category'], 'food')
        self.assertIn('Duplicate', response.data['invalid_rows'][1]['errors'][0])

    def test_preview_accepts_debit_credit_exports(self):
        content = (
            'Transaction Date,Narration,Debit,Credit\n'
            '2026-10-02,Bus pass,15.00,\n'
            '2026-10-03,Refund,,5.50\n'
        )
        response = self.client.post(
            '/api/transactions/import/preview/',
            {'file': self.upload(content)},
            format='multipart',
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual([row['record_type'] for row in response.data['transactions']], ['expense', 'income'])

    def test_import_saves_rows_only_for_authenticated_user(self):
        content = (
            'date,description,amount,type,category\n'
            '2026-10-01,Salary,2500,Credit,\n'
            '2026-10-02,Groceries,50,Debit,food\n'
        )
        preview = self.client.post(
            '/api/transactions/import/preview/',
            {'file': self.upload(content)},
            format='multipart',
        )
        response = self.client.post(
            '/api/transactions/import/',
            {'transactions': preview.data['transactions']},
            format='json',
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['imported_count'], 2)
        self.assertEqual(Income.objects.filter(user=self.user).count(), 1)
        self.assertEqual(Expense.objects.filter(user=self.user).count(), 1)
        self.assertFalse(Income.objects.filter(user=self.other_user).exists())
        self.assertFalse(Expense.objects.filter(user=self.other_user).exists())

    def test_import_preserves_comma_separated_tags(self):
        content = (
            'date,description,amount,type,category,tags\n'
            '2026-10-02,Groceries,50,Debit,food,"home, monthly"\n'
        )
        response = self.client.post(
            '/api/transactions/import/preview/',
            {'file': self.upload(content)},
            format='multipart',
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['transactions'][0]['tags'], ['home', 'monthly'])

        imported = self.client.post('/api/transactions/import/', {
            'transactions': response.data['transactions'],
        }, format='json')
        self.assertEqual(imported.status_code, 201, imported.data)
        expense = Expense.objects.get(user=self.user)
        self.assertEqual(set(expense.tags.values_list('name', flat=True)), {'home', 'monthly'})

    def test_existing_matches_are_flagged_and_skipped_unless_confirmed(self):
        Income.objects.create(
            user=self.user,
            source='Salary',
            amount='2500.00',
            received_on='2026-10-01',
        )
        content = 'date,description,amount,type\n2026-10-01,Salary,2500,Credit\n'
        preview = self.client.post(
            '/api/transactions/import/preview/',
            {'file': self.upload(content)},
            format='multipart',
        )

        self.assertEqual(preview.status_code, 200, preview.data)
        self.assertEqual(preview.data['valid_count'], 0)
        self.assertEqual(preview.data['possible_duplicate_count'], 1)

        skipped = self.client.post('/api/transactions/import/', {
            'transactions': preview.data['possible_duplicates'],
        }, format='json')
        self.assertEqual(skipped.status_code, 201)
        self.assertEqual(skipped.data['imported_count'], 0)
        self.assertEqual(skipped.data['skipped_duplicate_count'], 1)
        self.assertEqual(Income.objects.filter(user=self.user).count(), 1)

        confirmed = self.client.post('/api/transactions/import/', {
            'transactions': preview.data['possible_duplicates'],
            'allow_duplicates': True,
        }, format='json')
        self.assertEqual(confirmed.status_code, 201)
        self.assertEqual(confirmed.data['imported_count'], 1)
        self.assertEqual(Income.objects.filter(user=self.user).count(), 2)

    def test_invalid_confirmation_does_not_partially_import(self):
        response = self.client.post('/api/transactions/import/', {
            'transactions': [
                {
                    'record_type': 'income',
                    'date': '2026-10-01',
                    'description': 'Salary',
                    'amount': '100.00',
                },
                {
                    'record_type': 'expense',
                    'date': 'invalid',
                    'description': 'Bad row',
                    'amount': '25.00',
                },
            ],
        }, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Income.objects.filter(user=self.user).exists())
        self.assertFalse(Expense.objects.filter(user=self.user).exists())

    def test_import_confirmation_skips_duplicate_rows_in_request(self):
        row = {
            'record_type': 'expense',
            'date': '2026-10-02',
            'description': 'Groceries',
            'amount': '50.00',
            'category': 'food',
        }
        response = self.client.post('/api/transactions/import/', {
            'transactions': [row, row],
        }, format='json')

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['imported_count'], 1)
        self.assertEqual(response.data['skipped_duplicate_count'], 1)
        self.assertEqual(Expense.objects.filter(user=self.user).count(), 1)

    def test_rejects_missing_required_columns_and_oversized_row_count(self):
        missing_columns = self.client.post(
            '/api/transactions/import/preview/',
            {'file': self.upload('date,description\n2026-10-01,No amount')},
            format='multipart',
        )
        self.assertEqual(missing_columns.status_code, 400)

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(['date', 'description', 'amount'])
        for index in range(1001):
            writer.writerow(['2026-10-01', f'Row {index}', '1'])
        too_many_rows = self.client.post(
            '/api/transactions/import/preview/',
            {'file': self.upload(output.getvalue())},
            format='multipart',
        )
        self.assertEqual(too_many_rows.status_code, 400)
