# BudgetBuddy

BudgetBuddy is a full-stack personal finance and budgeting application built as an Infosys internship project. It helps users record income and expenses, plan budgets, track savings goals, manage recurring payments, generate reports, and receive account alerts.

The repository contains a Django REST API and a React/Vite single-page application.

## Features

- Email and password signup/login with Django token authentication
- Monthly dashboard with income, expenses, savings, carried balance, and budget allocation
- 90-day cash-flow forecast based on the last three completed months, with scheduled bills shown separately
- Income and expense records with categories and payment methods
- Category budgets, spending progress, paid status, and budget alerts
- Savings goals and contribution history
- Progressive 52-week savings challenges linked to savings goals
- Recurring payments with weekly, monthly, quarterly, and yearly schedules
- CSV transaction import with row preview, validation, and duplicate-row detection
- Editable and deletable income, expenses, and savings contributions
- Bulk transaction edits for expense categories, payment methods, and tags
- User-defined transaction tags with tag filtering and transaction search by merchant, category, tag, or exact amount
- Debt and loan balances with APR, due-date details, and payment history
- Money lent to others, with outstanding balances, repayment history, and linked expense/income records
- Investment holdings with buy/sell trade history and realized/unrealized gain or loss
- Successful login history and revocable per-device sessions
- Password changes in Security with current-password verification and configured strength validation
- Persistent dark theme and compact layout preferences for the signed-in workspace
- Date- and type-filtered transaction history with paginated results
- Monthly, annual, and custom reports with month-by-month totals and year-over-year comparisons
- CSV report export
- In-app notifications and optional Mailjet/SMTP email alerts
- Premium upgrade requests and premium insights
- Django admin panel for application management

## Tech Stack

| Area | Technology |
| --- | --- |
| Frontend | React 19, React Router, Vite |
| Backend | Django 5.2, Django REST Framework |
| Authentication | Django REST Framework token authentication |
| Local database | MySQL |
| Hosted database | PostgreSQL through `DATABASE_URL` |
| Email | Mailjet-compatible SMTP or Django console email backend |
| Static files | WhiteNoise |
| Frontend hosting | Vercel |
| Backend hosting | Render |

## Project Structure

```text
.
├── Backend/
│   ├── Backend/          # Django project settings and application code
│   ├── build.sh          # Render build and migration script
│   ├── manage.py
│   ├── requirements.txt  # Local/development dependencies
│   └── requirements-prod.txt
├── Frontend/
│   ├── src/
│   │   ├── components/   # Shared UI components
│   │   ├── pages/        # Application routes and screens
│   │   ├── App.jsx
│   │   └── api.js        # API client and token handling
│   ├── package.json
│   └── vite.config.js
├── render.yaml           # Render deployment blueprint
└── LICENSE
```

## Prerequisites

- Python 3.11 or newer
- Node.js 20 or newer and npm
- MySQL 8 or MariaDB for local development
- A virtual environment tool such as `venv`

## Local Development

### 1. Configure MySQL

Create a database and a dedicated application user:

```sql
CREATE DATABASE `budgetbuddy-clone`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER 'budgetbuddy'@'localhost' IDENTIFIED BY 'replace-with-a-password';
GRANT ALL PRIVILEGES ON `budgetbuddy-clone`.* TO 'budgetbuddy'@'localhost';
FLUSH PRIVILEGES;
```

On Linux, the Python MySQL driver may require MySQL development libraries:

```bash
# Debian/Ubuntu
sudo apt-get install default-libmysqlclient-dev build-essential pkg-config

# macOS with Homebrew
brew install mysql pkg-config
```

### 2. Start the backend

```bash
cd Backend
python -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py runserver
```

The API is available at `http://127.0.0.1:8000/`. The health check is `http://127.0.0.1:8000/api/health/`.

Update `Backend/.env` before starting Django:

```dotenv
DJANGO_SECRET_KEY=replace-with-a-unique-random-secret
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
DJANGO_CSRF_TRUSTED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173

DB_NAME=budgetbuddy-clone
DB_USER=budgetbuddy
DB_PASSWORD=replace-with-a-password
DB_HOST=127.0.0.1
DB_PORT=3306

CORS_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
APP_URL=http://localhost:5173
```

Generate a suitable secret locally with:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

### 3. Start the frontend

Open a second terminal:

```bash
cd Frontend
npm install
npm run dev
```

The frontend is available at `http://localhost:5173/`. Vite proxies `/api` requests to `http://127.0.0.1:8000`.

To use a separate hosted API instead of the Vite proxy, create `Frontend/.env.local`:

```dotenv
VITE_API_URL=https://your-budgetbuddy-api.example.com
```

Restart Vite after changing frontend environment variables. Never put private keys or credentials in `VITE_*` variables because Vite exposes them to browsers.

## Backend Environment Variables

| Variable | Required | Purpose |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | Yes | Django signing and encryption secret |
| `DJANGO_DEBUG` | No | Set to `True` only for local development |
| `DJANGO_ALLOWED_HOSTS` | Production | Comma-separated hosts allowed to serve the app |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Production | Comma-separated HTTPS origins trusted for CSRF |
| `DB_NAME` | Local MySQL | Database name |
| `DB_USER` | Local MySQL | Database username |
| `DB_PASSWORD` | Local MySQL | Database password |
| `DB_HOST` | Local MySQL | Database host; defaults to `127.0.0.1` |
| `DB_PORT` | Local MySQL | Database port; defaults to `3306` |
| `DATABASE_URL` | Hosted PostgreSQL | Overrides local MySQL settings |
| `CORS_ALLOWED_ORIGINS` | Production | Comma-separated frontend origins |
| `APP_URL` | Yes for links in email | Public frontend URL |
| `MAILJET_API_KEY` | Optional | Mailjet API key used as the SMTP username |
| `MAILJET_SECRET_KEY` | Optional | Mailjet API secret used as the SMTP password |
| `EMAIL_HOST` | Optional | SMTP host; defaults to `in-v3.mailjet.com` |
| `EMAIL_PORT` | Optional | SMTP port; defaults to `2525` |
| `DEFAULT_FROM_EMAIL` | Optional | Sender name and address |
| `ALERT_EMAILS_ASYNC` | Optional | Asynchronous alert delivery; defaults to `True` |
| `CRON_SECRET` | Optional | Bearer secret for the internal alert-scheduling endpoint |
| `DJANGO_SUPERUSER_USERNAME` | Optional | Admin username created during Render builds |
| `DJANGO_SUPERUSER_EMAIL` | Optional | Admin email created during Render builds |
| `DJANGO_SUPERUSER_PASSWORD` | Optional | Admin password created during Render builds |

If the Mailjet credentials are not configured, Django uses its console email backend and prints email content in the backend terminal.

## Main API Routes

The application uses token authentication. Send `Authorization: Token <token>` for protected endpoints.

| Method | Route | Purpose |
| --- | --- | --- |
| `POST` | `/api/signup/` | Create an account |
| `POST` | `/api/login/` | Obtain a token |
| `POST` | `/api/logout/` | Revoke the current token |
| `GET` | `/api/sessions/` | List active sessions and identify the current device |
| `DELETE` | `/api/sessions/<id>/` | Revoke one session |
| `DELETE` | `/api/sessions/others/` | Revoke every session except the current one |
| `GET` | `/api/login-history/` | List the latest 100 successful logins |
| `POST` | `/api/change-password/` | Change password after verifying the current password and validating the new one |
| `GET` | `/api/dashboard/` | Monthly overview, 90-day cash-flow forecast, and dashboard data |
| `GET/POST` | `/api/debts/` | List or add debt and loan accounts |
| `GET/PATCH/DELETE` | `/api/debts/<id>/` | Read, update, or delete a debt account |
| `POST` | `/api/debts/<id>/payments/` | Record a payment, update its balance, and create an expense |
| `GET/POST` | `/api/lent-money/` | List or record money lent to someone |
| `GET/PATCH/DELETE` | `/api/lent-money/<id>/` | Read, update, or delete a lent-money record |
| `POST` | `/api/lent-money/<id>/repayments/` | Record a borrower repayment and create income |
| `GET/POST` | `/api/investments/` | List or add portfolio investments |
| `GET/PATCH/DELETE` | `/api/investments/<id>/` | Read, update market price, or delete an investment |
| `POST` | `/api/investments/<id>/trades/` | Record an investment buy or sale |
| `GET` | `/api/transactions/` | Type/date/tag filters and search by merchant, category, tag, or exact amount |
| `PATCH` | `/api/transactions/bulk/` | Bulk-update tags and expense category/payment method for up to 100 selected records |
| `PATCH/DELETE` | `/api/transactions/<type>-<id>/` | Edit or delete an owned income, expense, or savings contribution |
| `GET` | `/api/tags/` | List the signed-in user's tags |
| `POST` | `/api/transactions/import/preview/` | Validate a CSV upload and preview importable rows |
| `POST` | `/api/transactions/import/` | Import reviewed income and expense rows |
| `POST` | `/api/records/` | Add income, expense, budget, or savings goal |
| `GET/POST` | `/api/recurring-payments/` | List or create recurring payments |
| `GET/PATCH/DELETE` | `/api/recurring-payments/<id>/` | Read, update, or delete a recurring payment |
| `POST` | `/api/recurring-payments/<id>/pay/` | Record a due recurring payment |
| `GET/POST` | `/api/savings-goals/` | List or create savings goals |
| `POST` | `/api/savings-goals/<id>/contribute/` | Add a contribution |
| `GET/POST` | `/api/savings-challenges/` | List challenges or start one for an existing savings goal |
| `POST` | `/api/savings-challenges/<id>/weeks/<week_number>/complete/` | Record a challenge-week deposit |
| `POST` | `/api/budgets/<id>/toggle-paid/` | Toggle budget paid status |
| `POST` | `/api/premium-request/` | Request a Premium upgrade |
| `GET` | `/api/notifications/` | List notifications |
| `POST` | `/api/notifications/read-all/` | Mark all notifications as read |
| `PATCH/DELETE` | `/api/notifications/<id>/` | Mark a notification read or dismiss it |
| `GET` | `/api/reports/` | Generate a financial report with `by_month` and `previous_by_month` series |
| `GET` | `/api/reports/export/` | Download report data as CSV |
| `GET/PATCH` | `/api/email-settings/` | Read or update email preferences |
| `POST` | `/api/email-settings/test/` | Send or print a test email |
| `GET` | `/api/health/` | Deployment health check |
| `POST` | `/api/internal/check-alerts/` | Run scheduled notification and email checks |

The Django admin is available at `/admin/`.

### Year-over-Year Comparisons

On **Reports**, choose **Year over year** and select a completed calendar year to compare it with the preceding year. The report shows monthly and total income, expenses, savings, and remaining balance side by side. Existing record-type and expense-category filters apply to both years; comparisons include only the signed-in user's records.

### Login History and Active Sessions

Open **Security** to review successful sign-ins and devices with active access, or change your password after confirming the current one. New passwords must match and pass Django's configured password validators. Each new login creates a separate session, and you can revoke one device or all other sessions; logging out revokes only the current session. Login history keeps the latest 100 successful sign-ins and records the IP address as seen by the server, browser/device user-agent, and time. Existing tokens are migrated into the new session format; their original IP and browser details were not available.

### Editing and Deleting Transactions

From **Transactions**, use **Edit** or **Delete** beside an entry. Updates and deletes are restricted to the signed-in user's records. Savings contribution edits/deletes also adjust the linked goal's current balance and status; edits that would exceed the goal target are rejected. Deletion is permanent.

### Debt and Loan Tracking

Open **Debts & loans** to add accounts with the lender, debt type, original amount, current balance, optional APR, minimum payment, and next due date. Record payments from an account card; each payment reduces the balance and creates an `other` expense so it is reflected in cash flow. The full payment amount is applied to the balance; APR is stored for reference and interest is not accrued automatically. Editing or deleting a payment expense also reconciles the debt balance. Accounts with payment history cannot be deleted.

The **Money lent** section tracks loans you have made to other people. Recording money lent creates an `other` expense; recording a repayment reduces the receivable balance and creates income. Principal repayments are not treated as interest. Editing or deleting linked transactions reconciles the receivable, and records with repayment history cannot be deleted.

### Investment Tracking

Open **Investments** to create portfolio holdings, then record buys and sales by quantity and unit price. Buys create expenses; sale proceeds create income. The ledger calculates average cost basis, realized gain/loss on sales, and unrealized gain/loss using a manually updated current price. Market prices are not fetched automatically; fees, taxes, and dividends are not included. Editing or deleting a linked transaction rebuilds the affected trade ledger; changes that would leave a sale without enough previously purchased units are rejected.

### Savings Challenges

Start a progressive 52-week challenge from the Savings goals page by choosing an active goal, a starting weekly amount, and a start date. The deposit target increases by that starting amount each week (week 1 is 1×, week 2 is 2×, through week 52 at 52×). A challenge reserves enough of the selected goal’s remaining target to finish; each check-in is saved as a normal contribution to that goal. Weeks that have started can be checked in out of order to catch up, while future weeks stay locked. Challenge-linked deposits must be recorded through the challenge; editing their amount is blocked, and deleting one reopens that week and reconciles the goal balance. This feature records user-confirmed deposits only; it does not move money automatically.

### Transaction Tags

Attach comma-separated tags when adding income or expenses, making savings contributions, or editing any transaction. Tags are private to each account, case-insensitive, and reusable across income, expenses, and savings contributions. A transaction can have up to 20 tags; each tag name can be up to 32 characters. The Transactions page lists and filters by tags. Tags with no remaining transaction associations are not shown in the tag filter.

### CSV Transaction Import

Open **Transactions**, choose a `.csv` file, select **Preview CSV**, review valid and skipped rows, then confirm the import. Files are parsed in memory and are not retained. Uploads are limited to 5 MB and 1,000 transaction rows. Identical rows within a single file are flagged and skipped. Exact matches already in your account are identified by date, type, amount, description, and (for expenses) category; they are skipped by default, but you can explicitly choose to import them.

The importer accepts UTF-8 CSV files with a header row. Required columns are `Date` and `Description`, plus either:

- `Amount`, optionally with `Type` (`income`/`credit` or `expense`/`debit`). If `Type` is omitted, positive amounts are income and negative amounts are expenses.
- Both `Debit` and `Credit` columns. A transaction row must have exactly one non-zero side.

Common aliases such as `Transaction Date`, `Merchant`, `Narration`, `Withdrawal`, and `Deposit` are recognized. Optional columns are `Category`, `Payment Method`, `Notes`, and `Tags`. Put multiple tags in a quoted cell separated by commas, for example `"travel, work"`. Dates should use `YYYY-MM-DD`, `DD/MM/YYYY`, or `DD-MM-YYYY`; ambiguous date formats are intentionally not inferred. Expense categories must use the application values (`housing`, `food`, `transport`, `utilities`, `healthcare`, `entertainment`, `shopping`, `education`, or `other`). Missing expense categories default to `other`. A header-only CSV template is available from the Transactions page.

## Testing

Run backend tests from the `Backend` directory:

```bash
python manage.py test
```

Run the frontend linter and production build:

```bash
cd Frontend
npm run lint
npm run build
```

Before a deployment, verify Django configuration and database migrations:

```bash
cd Backend
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate
```

## Scheduled Alerts

The `/api/internal/check-alerts/` endpoint creates daily budget, goal, recurring-payment, and other time-based alerts. Configure a cron service to call it with:

```bash
curl -X POST "https://your-api.example.com/api/internal/check-alerts/" \
  -H "Authorization: Bearer $CRON_SECRET"
```

Set `CRON_SECRET` on the backend. If it is empty, the endpoint returns `404` and is disabled.

## Deployment

### Render Backend

The repository includes a Render blueprint at [`render.yaml`](./render.yaml).

1. Create a PostgreSQL database or use a compatible hosted database.
2. In Render, select **New > Blueprint** and choose this repository.
3. Enter the database URL and configure `CORS_ALLOWED_ORIGINS`, `APP_URL`, and optional superuser values.
4. Set optional Mailjet and cron variables.
5. Deploy the generated `budgetbuddy-api` service.

The build command installs production dependencies, collects static assets, applies migrations, and optionally creates a Django superuser.

### Vercel Frontend

1. Import the `Frontend` directory as a Vercel project.
2. Set `VITE_API_URL` to the public Render API origin.
3. Deploy with the existing Vite build settings.
4. Set `CORS_ALLOWED_ORIGINS` on Django to the Vercel origin.
5. Set `APP_URL` to the Vercel origin so links in emails are correct.

The frontend SPA uses [`Frontend/vercel.json`](./Frontend/vercel.json) to route application paths to `index.html`.

## Useful Django Commands

```bash
cd Backend
python manage.py makemigrations
python manage.py migrate
python manage.py createsuperuser
python manage.py shell
python manage.py check
```

## Security and Production Notes

- Keep `.env`, database credentials, Django secrets, SMTP credentials, and cron secrets out of version control.
- Use HTTPS origins for `DJANGO_CSRF_TRUSTED_ORIGINS` and `CORS_ALLOWED_ORIGINS`.
- Set `DJANGO_DEBUG=False` in production.
- Restrict `DJANGO_ALLOWED_HOSTS` to real hostnames.
- Use a strong, unique database password and Django secret key.
- The frontend stores the API token in browser local storage; deploy only over HTTPS.

## License

This project is licensed under the [MIT License](./LICENSE).
