# BudgetBuddy frontend

The React and Vite application for BudgetBuddy. It includes account sign-in and
registration, a monthly overview, transaction history, budgets, savings goals,
contributions, and Premium upgrade requests.

## Run locally

```bash
npm install
npm run dev
```

By default, Vite proxies `/api` requests to Django at `http://127.0.0.1:8000`.
Set `VITE_API_URL` in a local `.env.local` file if the API is hosted elsewhere.
Do not include secrets in frontend environment variables; Vite exposes them to
the browser.

## Other commands

```bash
npm run lint
npm run build
npm run preview
```

The UI uses Django's token-authenticated `/api` endpoints. The backend must be
running and configured before sign-in or data operations will work.

On the **Transactions** page, upload UTF-8 CSV bank exports to preview and import
income and expenses. The file must have `Date` and `Description` columns plus
either an `Amount` column (optionally with `Type`) or both `Debit` and `Credit`
columns. The root README documents supported aliases, date formats, and limits.
Exact matches against existing records are skipped unless you confirm that you
want to import them anyway.

The same page also lets you edit or delete income, expense, and savings
contribution entries. Changing or removing a savings contribution updates its
linked goal balance.

Add reusable comma-separated tags to income, expenses, or savings contributions.
Tags can be filtered from the transaction history; the tag filter only shows
tags that are currently attached to a transaction.
