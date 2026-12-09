import { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { api, errorMessages } from '../api';
import Errors from '../components/Errors';

const CATEGORIES = [
  ['housing', 'Housing'], ['food', 'Food'], ['transport', 'Transport'],
  ['utilities', 'Utilities'], ['healthcare', 'Healthcare'], ['entertainment', 'Entertainment'],
  ['shopping', 'Shopping'], ['education', 'Education'], ['other', 'Other'],
];

const METHODS = [
  ['unspecified', 'Not specified'], ['upi', 'UPI'], ['cash', 'Cash'],
  ['debit_card', 'Debit card'], ['credit_card', 'Credit card'], ['bank_transfer', 'Bank transfer'],
  ['auto_debit', 'Auto-debit'], ['other', 'Other'],
];
const FREQUENCIES = [['weekly', 'Weekly'], ['monthly', 'Monthly'], ['quarterly', 'Every 3 months'], ['yearly', 'Yearly']];
const FORMS = {
  income: { label: 'Income', fields: [
    { name: 'source', label: 'Source', type: 'text' },
    { name: 'amount', label: 'Amount', type: 'number' },
    { name: 'received_on', label: 'Received on', type: 'date' },
    { name: 'tags', label: 'Tags (comma-separated)', type: 'text', optional: true },
    { name: 'notes', label: 'Notes', type: 'textarea', optional: true },
  ] },
  expense: { label: 'Expense', fields: [
    { name: 'category', label: 'Category', type: 'select' },
    { name: 'description', label: 'Description', type: 'text', optional: true },
    { name: 'amount', label: 'Amount', type: 'number' },
    { name: 'spent_on', label: 'Spent on', type: 'date' },
    { name: 'tags', label: 'Tags (comma-separated)', type: 'text', optional: true },
    { name: 'notes', label: 'Notes', type: 'textarea', optional: true },
  ] },
  budget: { label: 'Budget', fields: [
    { name: 'category', label: 'Category', type: 'select' },
    { name: 'amount', label: 'Amount', type: 'number' },
    { name: 'start_date', label: 'Start date', type: 'date' },
    { name: 'end_date', label: 'End date', type: 'date' },
  ] },
  goal: { label: 'Savings goal', fields: [
    { name: 'name', label: 'Goal name', type: 'text' },
    { name: 'target_amount', label: 'Target amount', type: 'number' },
    { name: 'current_amount', label: 'Already saved', type: 'number' },
    { name: 'target_date', label: 'Target date', type: 'date', optional: true },
  ] },
};
const AMOUNT_PROPS = {
  inputMode: 'decimal',
  autoComplete: 'off',
  pattern: '[0-9]+(\\.[0-9]{1,2})?',
  title: 'Enter an amount like 1500 or 1500.50',
};

const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };

export default function AddRecord() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const start = FORMS[params.get('record_type')] ? params.get('record_type') : 'income';

  const [type, setType] = useState(start);
  const [values, setValues] = useState({
    received_on: today(), spent_on: today(), start_date: today(), current_amount: '0', next_due: today(), frequency: 'monthly', payment_method: 'unspecified',
  });
  const [errors, setErrors] = useState([]);
  const [recurring, setRecurring] = useState(start === 'expense' && params.get('recurring') === '1');
  const [busy, setBusy] = useState(false);
  const schedule = type === 'expense' && recurring;
  const fields = schedule ? [
    { name: 'category', label: 'Category', type: 'select' },
    { name: 'description', label: 'Payment name (e.g. rent, EMI, subscription)', type: 'text' },
    { name: 'amount', label: 'Amount per payment', type: 'number' },
  ] : FORMS[type].fields;

  const onChange = (e) => setValues({ ...values, [e.target.name]: e.target.value });

  const onSubmit = async (e) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true); setErrors([]);
    const body = { record_type: type };
    FORMS[type].fields.forEach(({ name }) => {
      if (values[name] !== undefined && values[name] !== '') {
        body[name] = name === 'tags'
          ? values[name].split(',').map((tag) => tag.trim()).filter(Boolean)
          : values[name];
      }
    });
    try {
      if (schedule) {
        await api('/recurring-payments/', { method: 'POST', body: {
          name: values.description, category: values.category, amount: values.amount,
          frequency: values.frequency, next_due: values.next_due, payment_method: values.payment_method,
        } });
      } else {
        if (type === 'expense') body.payment_method = values.payment_method;
        await api('/records/', { method: 'POST', body });
      }
      navigate(type === 'goal' ? '/savings-goals' : '/dashboard');
    } catch (err) {
      setErrors(errorMessages(err));
    } finally { setBusy(false); }
  };

  return (
    <>
      <header className="bb-dash-header"><div><p className="bb-kicker"><i /> YOUR FINANCIAL WORKSPACE</p><h1>Add a record</h1><p>Track today’s money or plan an upcoming recurring bill.</p></div></header>
      <form className="card form bb-record-form" onSubmit={onSubmit}>
        <Errors messages={errors} />
        <label>What would you like to add?
          <select value={type} onChange={(e) => { setType(e.target.value); setErrors([]); setRecurring(false); }}>
            {Object.entries(FORMS).map(([key, f]) => (
              <option key={key} value={key}>{f.label}</option>
            ))}
          </select>
        </label>

        {type === 'expense' && <label className="bb-rec-switch"><input type="checkbox" checked={recurring} onChange={(e) => setRecurring(e.target.checked)} /><span><strong>Recurring payment</strong><small>Schedule a regular bill instead of recording an expense now.</small></span></label>}
        {fields.map((f) => (
          <label key={f.name}>{f.label}
            {f.type === 'select' ? (
              <select name={f.name} value={values[f.name] || ''} onChange={onChange} required>
                <option value="">Select…</option>
                {CATEGORIES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            ) : f.type === 'textarea' ? (
              <textarea name={f.name} rows="3" value={values[f.name] || ''} onChange={onChange} />
            ) : (
              <input
                type={f.type === 'number' ? 'text' : f.type}
                name={f.name}
                value={values[f.name] || ''}
                onChange={onChange}
                required={!f.optional}
                {...(f.type === 'number' ? AMOUNT_PROPS : {})}
              />
            )}
          </label>
        ))}
        {type === 'expense' && <label>Payment method<select name="payment_method" value={values.payment_method} onChange={onChange}>{METHODS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>}
        {schedule && <><label>Repeat<select name="frequency" value={values.frequency} onChange={onChange}>{FREQUENCIES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label><label>First due date<input type="date" name="next_due" value={values.next_due} min={today()} onChange={onChange} required /></label><p className="bb-rec-help">This is a reminder schedule only. No money is transferred. Confirm each due payment in your dashboard to record it as an expense.</p></>}
        <button className="bb-primary" disabled={busy}>{busy ? 'Saving…' : schedule ? 'Save recurring payment' : 'Save record'}</button>
      </form>
    </>
  );
}