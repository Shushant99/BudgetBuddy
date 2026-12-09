import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, errorMessages } from '../api';
import Errors from '../components/Errors';
import TransactionRow from '../components/TransactionRow';

const EMPTY = { record_type: 'all', from_date: '', to_date: '', tag: '', search: '' };
const CATEGORIES = [
  ['housing', 'Housing'], ['food', 'Food'], ['transport', 'Transport'],
  ['utilities', 'Utilities'], ['healthcare', 'Healthcare'], ['entertainment', 'Entertainment'],
  ['shopping', 'Shopping'], ['education', 'Education'], ['other', 'Other'],
];
const PAYMENT_METHODS = [
  ['unspecified', 'Not specified'], ['upi', 'UPI'], ['cash', 'Cash'],
  ['debit_card', 'Debit card'], ['credit_card', 'Credit card'],
  ['bank_transfer', 'Bank transfer'], ['auto_debit', 'Auto-debit'], ['other', 'Other'],
];

export default function Transactions() {
  const [filters, setFilters] = useState(EMPTY);
  const [page, setPage] = useState(1);
  const [result, setResult] = useState(null);
  const [errors, setErrors] = useState([]);
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [importErrors, setImportErrors] = useState([]);
  const [importMessage, setImportMessage] = useState('');
  const [includeDuplicates, setIncludeDuplicates] = useState(false);
  const [busy, setBusy] = useState(false);
  const [importRevision, setImportRevision] = useState(0);
  const [fileInputKey, setFileInputKey] = useState(0);
  const [editing, setEditing] = useState(null);
  const [editValues, setEditValues] = useState({});
  const [actionErrors, setActionErrors] = useState([]);
  const [actionMessage, setActionMessage] = useState('');
  const [actionBusy, setActionBusy] = useState(false);
  const [availableTags, setAvailableTags] = useState([]);
  const [tagErrors, setTagErrors] = useState([]);
  const [selectedIds, setSelectedIds] = useState(() => new Set());
  const [bulkCategory, setBulkCategory] = useState('');
  const [bulkPaymentMethod, setBulkPaymentMethod] = useState('');
  const [bulkTagMode, setBulkTagMode] = useState('keep');
  const [bulkTags, setBulkTags] = useState('');
  const hasSelectedExpenses = [...selectedIds].some((id) => id.startsWith('expense-'));
  const hasBulkChanges = bulkTagMode !== 'keep' || (hasSelectedExpenses && Boolean(bulkCategory || bulkPaymentMethod));

  useEffect(() => {
    let cancelled = false;
    api('/transactions/', { params: { ...filters, page } })
      .then((data) => {
        if (!cancelled) { setResult(data); setErrors([]); }
      })
      .catch((e) => { if (!cancelled) setErrors(errorMessages(e)); });
    return () => { cancelled = true; };
  }, [filters, page, importRevision]);

  useEffect(() => {
    let cancelled = false;
    api('/tags/')
      .then((data) => { if (!cancelled) { setAvailableTags(data); setTagErrors([]); } })
      .catch((e) => { if (!cancelled) setTagErrors(errorMessages(e)); });
    return () => { cancelled = true; };
  }, [importRevision]);

  const update = (e) => {
    setFilters({ ...filters, [e.target.name]: e.target.value });
    setPage(1);
    setResult(null);
    setErrors([]);
    setSelectedIds(new Set());
  };

  const startEditing = (transaction) => {
    setEditing(transaction);
    setEditValues({
      description: transaction.description || '',
      amount: String(transaction.amount),
      date: transaction.date,
      category: transaction.category_key || 'other',
      payment_method: transaction.payment_method || 'unspecified',
      notes: transaction.notes || '',
      tags: (transaction.tags || []).join(', '),
    });
    setActionErrors([]); setActionMessage('');
  };

  const saveTransaction = async (event) => {
    event.preventDefault();
    if (!editing || actionBusy) return;
    setActionBusy(true); setActionErrors([]); setActionMessage('');
    const body = editing.kind === 'income'
      ? {
        source: editValues.description,
        amount: editValues.amount,
        received_on: editValues.date,
        notes: editValues.notes,
        tags: editValues.tags.split(',').map((tag) => tag.trim()).filter(Boolean),
      }
      : editing.kind === 'expense'
        ? {
          description: editValues.description,
          amount: editValues.amount,
          spent_on: editValues.date,
          category: editValues.category,
          payment_method: editValues.payment_method,
          notes: editValues.notes,
          tags: editValues.tags.split(',').map((tag) => tag.trim()).filter(Boolean),
        }
        : {
          amount: editValues.amount,
          contributed_on: editValues.date,
          tags: editValues.tags.split(',').map((tag) => tag.trim()).filter(Boolean),
        };
    try {
      await api(`/transactions/${encodeURIComponent(editing.id)}/`, { method: 'PATCH', body });
      setEditing(null); setActionMessage('Transaction updated.');
      setImportRevision((revision) => revision + 1);
    } catch (e) {
      setActionErrors(errorMessages(e));
    } finally { setActionBusy(false); }
  };

  const deleteTransaction = async (transaction) => {
    const description = transaction.title || 'this transaction';
    if (!window.confirm(`Delete ${description}? This cannot be undone.`) || actionBusy) return;
    setActionBusy(true); setActionErrors([]); setActionMessage('');
    try {
      await api(`/transactions/${encodeURIComponent(transaction.id)}/`, { method: 'DELETE' });
      if (editing?.id === transaction.id) setEditing(null);
      setSelectedIds((previous) => {
        const next = new Set(previous);
        next.delete(transaction.id);
        return next;
      });
      setActionMessage('Transaction deleted.');
      setImportRevision((revision) => revision + 1);
    } catch (e) {
      setActionErrors(errorMessages(e));
    } finally { setActionBusy(false); }
  };

  const toggleSelection = (transactionId, checked) => {
    if (checked && !selectedIds.has(transactionId) && selectedIds.size >= 100) {
      setActionErrors(['Select no more than 100 transactions at a time.']);
      return;
    }
    const next = new Set(selectedIds);
    if (checked) next.add(transactionId);
    else next.delete(transactionId);
    setSelectedIds(next);
    setActionErrors([]);
  };

  const togglePageSelection = (pageIds, checked) => {
    const next = new Set(selectedIds);
    pageIds.forEach((id) => checked ? next.add(id) : next.delete(id));
    if (next.size > 100) {
      setActionErrors(['Select no more than 100 transactions at a time.']);
      return;
    }
    setSelectedIds(next);
    setActionErrors([]);
  };

  const applyBulkEdit = async (event) => {
    event.preventDefault();
    if (!selectedIds.size || actionBusy) return;
    const changes = {};
    if (bulkCategory) changes.category = bulkCategory;
    if (bulkPaymentMethod) changes.payment_method = bulkPaymentMethod;
    if (bulkTagMode === 'replace') {
      changes.tags = bulkTags.split(',').map((tag) => tag.trim()).filter(Boolean);
    } else if (bulkTagMode === 'clear') {
      changes.tags = [];
    }
    if (!Object.keys(changes).length) return;

    setActionBusy(true); setActionErrors([]); setActionMessage('');
    try {
      const response = await api('/transactions/bulk/', {
        method: 'PATCH',
        body: { ids: [...selectedIds], ...changes },
      });
      setSelectedIds(new Set());
      setBulkCategory(''); setBulkPaymentMethod(''); setBulkTagMode('keep'); setBulkTags('');
      setActionMessage(
        `Updated ${response.updated_count} selected transaction${response.updated_count === 1 ? '' : 's'}.` +
        ((changes.category || changes.payment_method)
          ? ` Expense fields updated on ${response.expense_count} selected expense${response.expense_count === 1 ? '' : 's'}.`
          : '')
      );
      setImportRevision((revision) => revision + 1);
    } catch (e) {
      setActionErrors(errorMessages(e));
    } finally { setActionBusy(false); }
  };

  const previewFile = async () => {
    if (!file || busy) return;
    setBusy(true); setImportErrors([]); setImportMessage('');
    const body = new FormData();
    body.append('file', file);
    try {
      setPreview(await api('/transactions/import/preview/', { method: 'POST', body }));
      setIncludeDuplicates(false);
    } catch (e) {
      setPreview(null);
      setImportErrors(errorMessages(e));
    } finally { setBusy(false); }
  };

  const importTransactions = async () => {
    const duplicatesToImport = includeDuplicates ? preview?.possible_duplicates || [] : [];
    if (!preview || !(preview.valid_count + duplicatesToImport.length) || busy) return;
    setBusy(true); setImportErrors([]); setImportMessage('');
    try {
      const response = await api('/transactions/import/', {
        method: 'POST',
        body: {
          transactions: [...preview.transactions, ...duplicatesToImport],
          allow_duplicates: includeDuplicates,
        },
      });
      setImportMessage(
        `Imported ${response.imported_count} transactions (${response.income_count} income, ${response.expense_count} expenses).` +
        (response.skipped_duplicate_count ? ` Skipped ${response.skipped_duplicate_count} possible duplicate${response.skipped_duplicate_count === 1 ? '' : 's'}.` : '')
      );
      setFile(null); setPreview(null); setFileInputKey((key) => key + 1);
      setIncludeDuplicates(false);
      setSelectedIds(new Set());
      setPage(1); setImportRevision((revision) => revision + 1);
    } catch (e) {
      setImportErrors(errorMessages(e));
    } finally { setBusy(false); }
  };

  return (
    <>
      <header className="page-header">
        <h1>Transaction history</h1>
        <Link className="btn" to="/add-record">＋ Add record</Link>
      </header>

      <section className="panel transaction-import-panel" aria-labelledby="transaction-import-title">
        <h2 id="transaction-import-title">Import transactions from CSV</h2>
        <p>
          Upload a CSV, review the rows, then choose which valid entries to add to your account.
          Include Date and Description plus Amount (optionally Type) or Debit and Credit columns.
          <a href="/transaction-import-template.csv" download> Download a CSV template</a>.
        </p>
        <div className="filters">
          <label>CSV file
            <input
              key={fileInputKey}
              type="file"
              accept=".csv,text/csv"
              onChange={(event) => {
                setFile(event.target.files?.[0] || null);
                setPreview(null); setImportErrors([]); setImportMessage(''); setIncludeDuplicates(false);
              }}
            />
          </label>
          <button type="button" className="ghost" disabled={!file || busy} onClick={previewFile}>
            {busy && !preview ? 'Reading…' : 'Preview CSV'}
          </button>
        </div>
        <Errors messages={importErrors} />
        {importMessage && <p className="alert info" role="status">{importMessage}</p>}
        {preview && <>
          <p role="status">
            {preview.valid_count} valid transaction{preview.valid_count === 1 ? '' : 's'} ready to import.
            {preview.invalid_count > 0 && ` ${preview.invalid_count} row${preview.invalid_count === 1 ? '' : 's'} will be skipped.`}
            {preview.possible_duplicate_count > 0 && ` ${preview.possible_duplicate_count} exact match${preview.possible_duplicate_count === 1 ? '' : 'es'} already exist in your account.`}
          </p>
          {[...preview.transactions, ...preview.possible_duplicates].length > 0 && <div className="transaction-import-table-wrap">
            <table className="transaction-import-table">
              <thead><tr><th>Date</th><th>Type</th><th>Description</th><th>Amount</th><th>Category</th><th>Tags</th><th>Status</th></tr></thead>
              <tbody>{[...preview.transactions.map((transaction) => ({ ...transaction, isDuplicate: false })),
                ...preview.possible_duplicates.map((transaction) => ({ ...transaction, isDuplicate: true }))]
                .slice(0, 10).map((transaction, index) => (
                <tr key={`${transaction.date}-${transaction.record_type}-${index}`}>
                  <td>{transaction.date}</td>
                  <td>{transaction.record_type}</td>
                  <td>{transaction.description || '—'}</td>
                  <td>{transaction.amount}</td>
                  <td>{transaction.record_type === 'expense' ? transaction.category : '—'}</td>
                  <td>{transaction.tags.join(', ') || '—'}</td>
                  <td>{transaction.isDuplicate ? 'Possible duplicate' : 'New'}</td>
                </tr>
              ))}</tbody>
            </table>
            {preview.valid_count + preview.possible_duplicate_count > 10 && <small>Showing the first 10 of {preview.valid_count + preview.possible_duplicate_count} valid rows.</small>}
          </div>}
          {preview.possible_duplicate_count > 0 && <label className="transaction-import-duplicates">
            <input
              type="checkbox"
              checked={includeDuplicates}
              disabled={busy}
              onChange={(event) => setIncludeDuplicates(event.target.checked)}
            />
            Import exact matches anyway
          </label>}
          {preview.invalid_rows.length > 0 && <details className="transaction-import-invalid">
            <summary>Review skipped rows</summary>
            <ul>{preview.invalid_rows.slice(0, 20).map((row) => (
              <li key={row.row}>Row {row.row}: {row.errors.join(' ')}</li>
            ))}</ul>
            {preview.invalid_count > 20 && <small>Showing the first 20 of {preview.invalid_count} skipped rows.</small>}
          </details>}
          <button type="button" disabled={!(preview.valid_count + (includeDuplicates ? preview.possible_duplicate_count : 0)) || busy} onClick={importTransactions}>
            {busy ? 'Importing…' : `Import ${preview.valid_count + (includeDuplicates ? preview.possible_duplicate_count : 0)} transaction${preview.valid_count + (includeDuplicates ? preview.possible_duplicate_count : 0) === 1 ? '' : 's'}`}
          </button>
        </>}
      </section>

      <div className="filters">
        <label className="transaction-filter-search">Search
          <input
            type="search"
            name="search"
            value={filters.search}
            onChange={update}
            placeholder="Merchant, category, tag or amount"
          />
        </label>
        <label>Type
          <select name="record_type" value={filters.record_type} onChange={update}>
            <option value="all">All</option>
            <option value="income">Income</option>
            <option value="expense">Expenses</option>
            <option value="savings">Savings</option>
          </select>
        </label>
        <label>From
          <input type="date" name="from_date" value={filters.from_date} onChange={update} />
        </label>
        <label>To
          <input type="date" name="to_date" value={filters.to_date} onChange={update} />
        </label>
        <label>Tag
          <select name="tag" value={filters.tag} onChange={update}>
            <option value="">All tags</option>
            {availableTags.map((tag) => <option key={tag.id} value={tag.name}>{tag.name}</option>)}
          </select>
        </label>
        <button className="ghost" onClick={() => { setFilters(EMPTY); setPage(1); setResult(null); setErrors([]); setSelectedIds(new Set()); }}>Clear</button>
      </div>

      {selectedIds.size > 0 && <form className="card form transaction-bulk-form" onSubmit={applyBulkEdit}>
        <div className="transaction-bulk-heading">
          <div>
            <h2>Bulk edit</h2>
            <p>{selectedIds.size} selected. Category and payment method apply only to expenses; tags apply to all selected transactions.</p>
          </div>
          <button type="submit" disabled={actionBusy || !hasBulkChanges}>
            {actionBusy ? 'Updating…' : 'Apply changes'}
          </button>
        </div>
        <div className="transaction-bulk-fields">
          <label>Expense category
            <select value={bulkCategory} disabled={actionBusy || !hasSelectedExpenses} onChange={(event) => setBulkCategory(event.target.value)}>
              <option value="">No change</option>
              {CATEGORIES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <label>Expense payment method
            <select value={bulkPaymentMethod} disabled={actionBusy || !hasSelectedExpenses} onChange={(event) => setBulkPaymentMethod(event.target.value)}>
              <option value="">No change</option>
              {PAYMENT_METHODS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <label>Tags
            <select value={bulkTagMode} disabled={actionBusy} onChange={(event) => setBulkTagMode(event.target.value)}>
              <option value="keep">Keep existing tags</option>
              <option value="replace">Replace tags</option>
              <option value="clear">Remove all tags</option>
            </select>
          </label>
          {bulkTagMode === 'replace' && <label>Replacement tags
            <input
              type="text"
              value={bulkTags}
              disabled={actionBusy}
              onChange={(event) => setBulkTags(event.target.value)}
              placeholder="Comma-separated; leave blank to clear"
            />
          </label>}
        </div>
      </form>}

      <Errors messages={errors} />
      <Errors messages={tagErrors} />
      {actionMessage && <p className="alert info" role="status">{actionMessage}</p>}
      <Errors messages={actionErrors} />
      {editing && <form className="card form transaction-edit-form" onSubmit={saveTransaction}>
        <h2>Edit {editing.kind === 'savings' ? 'savings contribution' : editing.kind}</h2>
        {editing.kind === 'savings' && <p>Goal: {editing.title}. Changing or deleting this contribution also updates the goal balance.</p>}
        {editing.kind !== 'savings' && <label>{editing.kind === 'income' ? 'Source' : 'Description'}
          <input
            type="text"
            maxLength={editing.kind === 'income' ? 100 : 200}
            value={editValues.description}
            onChange={(event) => setEditValues({ ...editValues, description: event.target.value })}
            required={editing.kind === 'income'}
          />
        </label>}
        {editing.kind === 'expense' && <>
          <label>Category
            <select value={editValues.category} onChange={(event) => setEditValues({ ...editValues, category: event.target.value })}>
              {CATEGORIES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <label>Payment method
            <select value={editValues.payment_method} onChange={(event) => setEditValues({ ...editValues, payment_method: event.target.value })}>
              {PAYMENT_METHODS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
        </>}
        <label>Amount
          <input
            type="number"
            min="0.01"
            step="0.01"
            value={editValues.amount}
            onChange={(event) => setEditValues({ ...editValues, amount: event.target.value })}
            required
          />
        </label>
        <label>{editing.kind === 'income' ? 'Received on' : editing.kind === 'savings' ? 'Contributed on' : 'Spent on'}
          <input
            type="date"
            value={editValues.date}
            onChange={(event) => setEditValues({ ...editValues, date: event.target.value })}
            required
          />
        </label>
        {editing.kind !== 'savings' && <label>Notes
          <textarea
            rows="3"
            value={editValues.notes}
            onChange={(event) => setEditValues({ ...editValues, notes: event.target.value })}
          />
        </label>}
        <label>Tags (comma-separated)
          <input
            type="text"
            value={editValues.tags}
            onChange={(event) => setEditValues({ ...editValues, tags: event.target.value })}
          />
        </label>
        <div className="transaction-edit-actions">
          <button type="submit" disabled={actionBusy}>{actionBusy ? 'Saving…' : 'Save changes'}</button>
          <button type="button" className="ghost" disabled={actionBusy} onClick={() => setEditing(null)}>Cancel</button>
        </div>
      </form>}

      <section className="panel">
        {!result ? (errors.length ? null : <p>Loading…</p>) : (
          <>
            <h2>{result.count} transaction{result.count === 1 ? '' : 's'}</h2>
            <div className="transaction-selection-bar">
              <label>
                <input
                  type="checkbox"
                  checked={result.results.length > 0 && result.results.every((transaction) => selectedIds.has(transaction.id))}
                  onChange={(event) => togglePageSelection(result.results.map((transaction) => transaction.id), event.target.checked)}
                />
                Select all on this page
              </label>
              <span>{selectedIds.size} selected across pages</span>
            </div>
            {result.results.map((t) => (
              <TransactionRow
                key={t.id}
                t={t}
                onEdit={startEditing}
                onDelete={deleteTransaction}
                busy={actionBusy}
                selected={selectedIds.has(t.id)}
                onSelect={toggleSelection}
              />
            ))}
            {result.num_pages > 1 && (
              <div className="pager">
                <button className="ghost" disabled={page <= 1} onClick={() => { setResult(null); setPage(page - 1); }}>Previous</button>
                <span>Page {result.page} of {result.num_pages}</span>
                <button className="ghost" disabled={page >= result.num_pages} onClick={() => { setResult(null); setPage(page + 1); }}>Next</button>
              </div>
            )}
          </>
        )}
      </section>
    </>
  );
}