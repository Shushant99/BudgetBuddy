import csv
import io
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework import serializers

from Backend.models import Expense, Income
from Backend.serializers import (
    TransactionImportRequestSerializer, TransactionImportRowSerializer, resolve_tags,
)

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_ROWS = 1000

HEADER_ALIASES = {
    'date': {'date', 'transaction date', 'trans date'},
    'description': {'description', 'merchant', 'narration', 'details', 'name'},
    'amount': {'amount', 'transaction amount', 'value'},
    'record_type': {'type', 'transaction type', 'record type', 'direction'},
    'debit': {'debit', 'withdrawal', 'money out'},
    'credit': {'credit', 'deposit', 'money in'},
    'category': {'category'},
    'payment_method': {'payment method'},
    'notes': {'notes', 'note', 'memo'},
    'tags': {'tags', 'labels'},
}

TYPE_ALIASES = {
    'income': 'income',
    'credit': 'income',
    'deposit': 'income',
    'money in': 'income',
    'expense': 'expense',
    'debit': 'expense',
    'withdrawal': 'expense',
    'money out': 'expense',
}


def normalize_header(value):
    return ' '.join(value.strip().lower().replace('_', ' ').replace('-', ' ').split())


def parse_date(value):
    value = value.strip()
    try:
        return date.fromisoformat(value)
    except ValueError:
        for date_format in ('%d/%m/%Y', '%d-%m-%Y'):
            try:
                return datetime.strptime(value, date_format).date()
            except ValueError:
                continue
    raise ValueError('Use YYYY-MM-DD or DD/MM/YYYY for dates.')


def parse_amount(value):
    cleaned = value.strip().replace(',', '').replace('₹', '').replace('$', '').strip()
    try:
        amount = Decimal(cleaned)
    except (InvalidOperation, ValueError):
        raise ValueError('Enter a valid amount.')
    if not amount.is_finite() or amount == 0:
        raise ValueError('Amount must be greater than zero.')
    return amount


def map_headers(headers):
    found = {}
    for header in headers:
        normalized = normalize_header(header or '')
        matches = [key for key, aliases in HEADER_ALIASES.items() if normalized in aliases]
        if len(matches) > 1:
            raise ValueError(f'Column "{header}" is ambiguous.')
        if matches:
            key = matches[0]
            if key in found:
                raise ValueError(f'Multiple columns match "{key}".')
            found[key] = header

    if 'date' not in found or 'description' not in found:
        raise ValueError('CSV must include Date and Description columns.')
    if 'amount' not in found and not {'debit', 'credit'}.issubset(found):
        raise ValueError('CSV must include Amount, or both Debit and Credit columns.')
    return found


def row_value(row, headers, key):
    column = headers.get(key)
    return (row.get(column) or '').strip() if column else ''


def normalize_row(row, headers):
    transaction_date = parse_date(row_value(row, headers, 'date'))
    description = row_value(row, headers, 'description')
    if not description:
        raise ValueError('Description cannot be blank.')

    type_value = row_value(row, headers, 'record_type').lower()
    if 'amount' in headers:
        raw_amount = parse_amount(row_value(row, headers, 'amount'))
        if type_value:
            record_type = TYPE_ALIASES.get(type_value)
            if not record_type:
                raise ValueError('Type must be income/credit or expense/debit.')
        else:
            record_type = 'expense' if raw_amount < 0 else 'income'
        amount = abs(raw_amount)
    else:
        debit_text = row_value(row, headers, 'debit')
        credit_text = row_value(row, headers, 'credit')
        debit = parse_amount(debit_text) if debit_text else Decimal('0')
        credit = parse_amount(credit_text) if credit_text else Decimal('0')
        if debit and credit:
            raise ValueError('A row cannot contain both a Debit and a Credit amount.')
        if not debit and not credit:
            raise ValueError('Enter a Debit or Credit amount.')
        record_type, amount = ('expense', debit) if debit else ('income', credit)
        if type_value:
            declared_type = TYPE_ALIASES.get(type_value)
            if not declared_type or declared_type != record_type:
                raise ValueError('Type does not match the Debit or Credit column.')

    category = row_value(row, headers, 'category').lower() or Expense.Category.OTHER
    payment_method = (
        row_value(row, headers, 'payment_method').lower().replace(' ', '_')
        or Expense.PaymentMethod.UNSPECIFIED
    )
    return {
        'record_type': record_type,
        'date': transaction_date.isoformat(),
        'description': description,
        'amount': str(amount),
        'category': category,
        'payment_method': payment_method,
        'notes': row_value(row, headers, 'notes'),
        'tags': [
            ' '.join(tag.split())
            for tag in row_value(row, headers, 'tags').split(',')
            if tag.strip()
        ],
    }


def transaction_signature(record_type, transaction_date, description, amount, category):
    date_value = transaction_date.isoformat() if hasattr(transaction_date, 'isoformat') else str(transaction_date)
    return (
        record_type,
        date_value,
        description.strip().casefold(),
        Decimal(str(amount)),
        category if record_type == 'expense' else '',
    )


def existing_signatures(user, transactions):
    if not transactions:
        return set()
    dates = [date.fromisoformat(item['date']) for item in transactions]
    date_range = (min(dates), max(dates))
    signatures = {
        transaction_signature('income', transaction_date, source, amount, '')
        for transaction_date, source, amount in Income.objects.filter(
            user=user, received_on__range=date_range,
        ).values_list('received_on', 'source', 'amount')
    }
    signatures.update(
        transaction_signature('expense', transaction_date, description, amount, category)
        for transaction_date, description, amount, category in Expense.objects.filter(
            user=user, spent_on__range=date_range,
        ).values_list('spent_on', 'description', 'amount', 'category')
    )
    return signatures


@api_view(['POST'])
@parser_classes([MultiPartParser, FormParser])
def transaction_import_preview(request):
    uploaded_file = request.FILES.get('file')
    if uploaded_file is None:
        return Response({'file': ['Choose a CSV file to preview.']}, status=400)
    if uploaded_file.size > MAX_FILE_BYTES:
        return Response({'file': ['CSV file must be 5 MB or smaller.']}, status=400)

    raw_content = uploaded_file.read(MAX_FILE_BYTES + 1)
    if len(raw_content) > MAX_FILE_BYTES:
        return Response({'file': ['CSV file must be 5 MB or smaller.']}, status=400)
    try:
        text = raw_content.decode('utf-8-sig')
    except UnicodeDecodeError:
        return Response({'file': ['CSV must use UTF-8 encoding.']}, status=400)

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or not any(header and header.strip() for header in reader.fieldnames):
        return Response({'file': ['CSV must include a header row.']}, status=400)
    try:
        headers = map_headers(reader.fieldnames)
    except ValueError as exc:
        return Response({'file': [str(exc)]}, status=400)

    transactions = []
    invalid_rows = []
    seen = set()
    row_count = 0
    for line_number, row in enumerate(reader, start=2):
        if not any(value and value.strip() for value in row.values() if isinstance(value, str)):
            continue
        row_count += 1
        if row_count > MAX_ROWS:
            return Response({'file': ['CSV can contain at most 1,000 transactions.']}, status=400)
        if None in row:
            invalid_rows.append({'row': line_number, 'errors': ['Row has more values than the header.']})
            continue
        try:
            normalized = normalize_row(row, headers)
            serializer = TransactionImportRowSerializer(data=normalized)
            serializer.is_valid(raise_exception=True)
            item = serializer.data
            signature = transaction_signature(
                item['record_type'], item['date'], item['description'], item['amount'], item['category'],
            )
            if signature in seen:
                invalid_rows.append({'row': line_number, 'errors': ['Duplicate transaction row in this CSV.']})
                continue
            seen.add(signature)
            transactions.append(item)
        except ValueError as exc:
            invalid_rows.append({'row': line_number, 'errors': [str(exc)]})
        except serializers.ValidationError as exc:
            details = exc.detail
            if isinstance(details, dict):
                messages = [
                    str(message)
                    for field_errors in details.values()
                    for message in (field_errors if isinstance(field_errors, list) else [field_errors])
                ]
            else:
                messages = [str(message) for message in details]
            invalid_rows.append({'row': line_number, 'errors': messages})

    if not transactions and not invalid_rows:
        return Response({'file': ['CSV does not contain any transactions.']}, status=400)
    saved_signatures = existing_signatures(request.user, transactions)
    unique_transactions = []
    possible_duplicates = []
    for item in transactions:
        signature = transaction_signature(
            item['record_type'], item['date'], item['description'], item['amount'], item['category'],
        )
        (possible_duplicates if signature in saved_signatures else unique_transactions).append(item)
    return Response({
        'transactions': unique_transactions,
        'possible_duplicates': possible_duplicates,
        'invalid_rows': invalid_rows,
        'valid_count': len(unique_transactions),
        'possible_duplicate_count': len(possible_duplicates),
        'invalid_count': len(invalid_rows),
    })


@api_view(['POST'])
def transaction_import(request):
    payload = TransactionImportRequestSerializer(data=request.data)
    payload.is_valid(raise_exception=True)
    rows = payload.validated_data['transactions']
    allow_duplicates = payload.validated_data['allow_duplicates']
    signature_rows = [{
        'date': row['date'].isoformat(),
        'record_type': row['record_type'],
        'description': row['description'],
        'amount': row['amount'],
        'category': row['category'],
    } for row in rows]
    saved_signatures = existing_signatures(request.user, signature_rows)

    user = request.user
    income_records = []
    expense_records = []
    tag_assignments = []
    skipped_duplicate_count = 0
    for row in rows:
        signature = transaction_signature(
            row['record_type'], row['date'], row['description'], row['amount'], row['category'],
        )
        if signature in saved_signatures and not allow_duplicates:
            skipped_duplicate_count += 1
            continue
        if not allow_duplicates:
            saved_signatures.add(signature)
        if row['record_type'] == 'income':
            record = Income(
                user=user,
                source=row['description'],
                amount=row['amount'],
                received_on=row['date'],
                notes=row.get('notes', ''),
            )
            income_records.append(record)
        else:
            record = Expense(
                user=user,
                category=row['category'],
                description=row['description'],
                amount=row['amount'],
                spent_on=row['date'],
                payment_method=row['payment_method'],
                notes=row.get('notes', ''),
            )
            expense_records.append(record)
        tag_assignments.append((record, row.get('tags', [])))

    with transaction.atomic():
        Income.objects.bulk_create(income_records)
        Expense.objects.bulk_create(expense_records)
        for record, names in tag_assignments:
            if names:
                record.tags.set(resolve_tags(user, names))
    return Response({
        'imported_count': len(income_records) + len(expense_records),
        'income_count': len(income_records),
        'expense_count': len(expense_records),
        'skipped_duplicate_count': skipped_duplicate_count,
    }, status=201)
