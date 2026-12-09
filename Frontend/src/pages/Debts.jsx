import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, errorMessages } from '../api';
import { money } from '../utils';

const TYPES = [
  ['credit_card', 'Credit card'], ['personal_loan', 'Personal loan'], ['auto_loan', 'Auto loan'],
  ['student_loan', 'Student loan'], ['mortgage', 'Mortgage'], ['other', 'Other'],
];
const METHODS = [
  ['unspecified', 'Not specified'], ['upi', 'UPI'], ['cash', 'Cash'],
  ['debit_card', 'Debit card'], ['credit_card', 'Credit card'],
  ['bank_transfer', 'Bank transfer'], ['auto_debit', 'Auto-debit'], ['other', 'Other'],
];
const AMOUNT_PROPS = {
  inputMode: 'decimal',
  autoComplete: 'off',
  pattern: '[0-9]+(\\.[0-9]{1,2})?',
  title: 'Enter an amount like 1500 or 1500.50',
};
const today = () => {
  const date = new Date();
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
};
const emptyDebt = () => ({
  name: '', lender: '', debt_type: 'other', original_amount: '', current_balance: '',
  interest_rate: '', minimum_payment: '', due_date: '',
});
const emptyPayment = () => ({ amount: '', paid_on: today(), payment_method: 'unspecified' });
const emptyLentMoney = () => ({
  person_name: '', purpose: '', amount: '', lent_on: today(), due_date: '', payment_method: 'unspecified',
});
const emptyRepayment = () => ({ amount: '', received_on: today(), payment_method: 'unspecified' });

export default function Debts() {
  const [debts, setDebts] = useState(null);
  const [lentMoney, setLentMoney] = useState(null);
  const [form, setForm] = useState(emptyDebt);
  const [lentForm, setLentForm] = useState(emptyLentMoney);
  const [editingDebtId, setEditingDebtId] = useState(null);
  const [payments, setPayments] = useState({});
  const [repayments, setRepayments] = useState({});
  const [message, setMessage] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [busy, setBusy] = useState(false);

  const fetchAccounts = useCallback(
    () => Promise.all([api('/debts/'), api('/lent-money/')]),
    [],
  );
  const load = useCallback(async () => {
    try {
      const [debtRows, lentRows] = await fetchAccounts();
      setDebts(debtRows);
      setLentMoney(lentRows);
      setLoadError('');
    } catch (error) {
      const text = errorMessages(error).join(' ');
      setLoadError(text);
      setMessage({ type: 'error', text });
    }
  }, [fetchAccounts]);
  useEffect(() => {
    let cancelled = false;
    fetchAccounts()
      .then(([debtRows, lentRows]) => {
        if (!cancelled) {
          setDebts(debtRows);
          setLentMoney(lentRows);
        }
      })
      .catch((error) => {
        if (!cancelled) {
          setLoadError(errorMessages(error).join(' '));
          setMessage({ type: 'error', text: errorMessages(error).join(' ') });
        }
      });
    return () => { cancelled = true; };
  }, [fetchAccounts]);

  const changeForm = (event) => {
    setForm((previous) => ({ ...previous, [event.target.name]: event.target.value }));
  };
  const changeLentForm = (event) => {
    setLentForm((previous) => ({ ...previous, [event.target.name]: event.target.value }));
  };
  const changePayment = (debtId, name, value) => {
    setPayments((previous) => ({
      ...previous,
      [debtId]: { ...emptyPayment(), ...previous[debtId], [name]: value },
    }));
  };
  const changeRepayment = (loanId, name, value) => {
    setRepayments((previous) => ({
      ...previous,
      [loanId]: { ...emptyRepayment(), ...previous[loanId], [name]: value },
    }));
  };

  const saveDebt = async (event) => {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setMessage(null);
    const body = {
      ...form,
      interest_rate: form.interest_rate || null,
      minimum_payment: form.minimum_payment || null,
      due_date: form.due_date || null,
    };
    try {
      await api(editingDebtId ? `/debts/${editingDebtId}/` : '/debts/', {
        method: editingDebtId ? 'PATCH' : 'POST',
        body,
      });
      setForm(emptyDebt());
      setEditingDebtId(null);
      setMessage({ type: 'info', text: editingDebtId ? 'Debt updated.' : 'Debt added.' });
      await load();
    } catch (error) {
      setMessage({ type: 'error', text: errorMessages(error).join(' ') });
    } finally {
      setBusy(false);
    }
  };

  const recordPayment = async (debt) => {
    if (busy) return;
    setBusy(true);
    setMessage(null);
    try {
      await api(`/debts/${debt.id}/payments/`, {
        method: 'POST',
        body: payments[debt.id] || emptyPayment(),
      });
      setPayments((previous) => ({ ...previous, [debt.id]: emptyPayment() }));
      setMessage({ type: 'info', text: 'Payment recorded and added to expenses.' });
      await load();
    } catch (error) {
      setMessage({ type: 'error', text: errorMessages(error).join(' ') });
    } finally {
      setBusy(false);
    }
  };

  const lendMoney = async (event) => {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setMessage(null);
    try {
      await api('/lent-money/', {
        method: 'POST',
        body: { ...lentForm, due_date: lentForm.due_date || null },
      });
      setLentForm(emptyLentMoney());
      setMessage({ type: 'info', text: 'Loan recorded as an expense.' });
      await load();
    } catch (error) {
      setMessage({ type: 'error', text: errorMessages(error).join(' ') });
    } finally {
      setBusy(false);
    }
  };

  const recordRepayment = async (loan) => {
    if (busy) return;
    setBusy(true);
    setMessage(null);
    try {
      await api(`/lent-money/${loan.id}/repayments/`, {
        method: 'POST',
        body: repayments[loan.id] || emptyRepayment(),
      });
      setRepayments((previous) => ({ ...previous, [loan.id]: emptyRepayment() }));
      setMessage({ type: 'info', text: 'Repayment recorded as income.' });
      await load();
    } catch (error) {
      setMessage({ type: 'error', text: errorMessages(error).join(' ') });
    } finally {
      setBusy(false);
    }
  };

  const deleteLentMoney = async (loan) => {
    if (busy || !window.confirm(`Delete the loan to ${loan.person_name}? Loans with repayment history cannot be deleted.`)) return;
    setBusy(true);
    setMessage(null);
    try {
      await api(`/lent-money/${loan.id}/`, { method: 'DELETE' });
      setMessage({ type: 'info', text: 'Loan record and its expense were deleted.' });
      await load();
    } catch (error) {
      setMessage({ type: 'error', text: errorMessages(error).join(' ') });
    } finally {
      setBusy(false);
    }
  };

  const deleteDebt = async (debt) => {
    if (busy || !window.confirm(`Delete ${debt.name}? Debts with payment history cannot be deleted.`)) return;
    setBusy(true);
    setMessage(null);
    try {
      await api(`/debts/${debt.id}/`, { method: 'DELETE' });
      setMessage({ type: 'info', text: 'Debt deleted.' });
      await load();
    } catch (error) {
      setMessage({ type: 'error', text: errorMessages(error).join(' ') });
    } finally {
      setBusy(false);
    }
  };

  const editDebt = (debt) => {
    setEditingDebtId(debt.id);
    setForm({
      name: debt.name,
      lender: debt.lender,
      debt_type: debt.debt_type,
      original_amount: debt.original_amount,
      current_balance: debt.current_balance,
      interest_rate: debt.interest_rate ?? '',
      minimum_payment: debt.minimum_payment ?? '',
      due_date: debt.due_date ?? '',
    });
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const debtType = (value) => TYPES.find(([key]) => key === value)?.[1] || value;

  return <>
    <header className="bb-dash-header">
      <div><p className="bb-kicker"><i /> YOUR FINANCIAL WORKSPACE</p><h1>Debts & loans</h1><p>Track outstanding balances and record payments.</p></div>
    </header>
    {message && <p className={`alert ${message.type}`} role={message.type === 'error' ? 'alert' : 'status'}>{message.text}</p>}

    <form className="card form bb-record-form bb-debt-form" onSubmit={saveDebt}>
      <h2>{editingDebtId ? 'Edit debt details' : 'Add a debt or loan'}</h2>
      <label>Account name<input name="name" value={form.name} onChange={changeForm} maxLength="100" required /></label>
      <label>Lender (optional)<input name="lender" value={form.lender} onChange={changeForm} maxLength="100" /></label>
      <label>Debt type<select name="debt_type" value={form.debt_type} onChange={changeForm}>{TYPES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>Original amount<input type="text" name="original_amount" value={form.original_amount} onChange={changeForm} required {...AMOUNT_PROPS} /></label>
      <label>Current balance<input type="text" name="current_balance" value={form.current_balance} onChange={changeForm} required {...AMOUNT_PROPS} /></label>
      <label>Interest rate (APR %, optional)<input type="number" name="interest_rate" min="0" max="100" step="0.01" value={form.interest_rate} onChange={changeForm} /></label>
      <label>Minimum payment (optional)<input type="text" name="minimum_payment" value={form.minimum_payment} onChange={changeForm} {...AMOUNT_PROPS} /></label>
      <label>Next due date (optional)<input type="date" name="due_date" value={form.due_date} onChange={changeForm} /></label>
      <p className="bb-rec-help">Payments reduce the recorded balance by the full payment amount. Interest is tracked as APR only; it is not accrued automatically.</p>
      <div className="bb-debt-form-actions">
        <button className="bb-primary" disabled={busy}>{busy ? 'Saving…' : editingDebtId ? 'Save changes' : 'Add debt'}</button>
        {editingDebtId && <button type="button" className="ghost" onClick={() => { setEditingDebtId(null); setForm(emptyDebt()); }}>Cancel edit</button>}
      </div>
    </form>

    <section className="bb-debt-list" aria-label="Your debts and loans">
      <h2>Your accounts</h2>
      {debts === null && (loadError
        ? <button className="ghost" type="button" onClick={load}>Try loading again</button>
        : <p role="status">Loading debts…</p>)}
      {debts?.length === 0 && <p>No debts added yet.</p>}
      {debts?.map((debt) => {
        const progress = Number(debt.original_amount) > 0
          ? Math.max(0, Math.min(100, (1 - Number(debt.current_balance) / Number(debt.original_amount)) * 100))
          : 0;
        const payment = payments[debt.id] || emptyPayment();
        return <article className="card bb-debt-card" key={debt.id}>
          <div className="bb-debt-heading">
            <div><h3>{debt.name}</h3><small>{debtType(debt.debt_type)}{debt.lender ? ` · ${debt.lender}` : ''}</small></div>
            <span className={`bb-rec-status ${Number(debt.current_balance) === 0 ? '' : 'due'}`}>
              {Number(debt.current_balance) === 0 ? 'Paid off' : 'Active'}
            </span>
          </div>
          <div className="bb-debt-balances">
            <div><small>Outstanding</small><strong>{money(debt.current_balance)}</strong></div>
            <div><small>Original amount</small><strong>{money(debt.original_amount)}</strong></div>
            {debt.interest_rate != null && <div><small>APR</small><strong>{Number(debt.interest_rate)}%</strong></div>}
            {debt.minimum_payment != null && <div><small>Minimum payment</small><strong>{money(debt.minimum_payment)}</strong></div>}
            {debt.due_date && <div><small>Next due</small><strong>{debt.due_date}</strong></div>}
          </div>
          <div className="bb-debt-progress" role="progressbar" aria-label={`${debt.name} paid down`} aria-valuemin="0" aria-valuemax="100" aria-valuenow={Math.round(progress)}><span style={{ width: `${progress}%` }} /></div>
          {Number(debt.current_balance) > 0 && <form className="bb-debt-payment" onSubmit={(event) => { event.preventDefault(); recordPayment(debt); }}>
            <h4>Record a payment</h4>
            <label>Amount<input type="text" inputMode="decimal" pattern="[0-9]+(\\.[0-9]{1,2})?" title="Enter an amount like 1500 or 1500.50" value={payment.amount} onChange={(event) => changePayment(debt.id, 'amount', event.target.value)} required /></label>
            <label>Paid on<input type="date" value={payment.paid_on} onChange={(event) => changePayment(debt.id, 'paid_on', event.target.value)} required /></label>
            <label>Payment method<select value={payment.payment_method} onChange={(event) => changePayment(debt.id, 'payment_method', event.target.value)}>{METHODS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
            <button className="bb-primary" disabled={busy}>{busy ? 'Saving…' : 'Record payment'}</button>
          </form>}
          <div className="bb-debt-history">
            <h4>Payment history</h4>
            {debt.payments.length ? <ul>{debt.payments.map((item) => <li key={item.id}><span>{item.paid_on}</span><strong>{money(item.amount)}</strong><Link to="/transactions">View transactions</Link></li>)}</ul> : <p>No payments recorded yet.</p>}
          </div>
          <div className="bb-debt-actions">
            <button type="button" className="ghost" disabled={busy} onClick={() => editDebt(debt)}>Edit details</button>
            <button type="button" className="ghost bb-debt-delete" disabled={busy} onClick={() => deleteDebt(debt)}>Delete debt</button>
          </div>
        </article>;
      })}
    </section>

    <section className="bb-lent-money" aria-label="Money lent to others">
      <header className="bb-debt-section-head">
        <div><h2>Money lent</h2><p>Track money owed back to you.</p></div>
      </header>
      <form className="card form bb-record-form bb-debt-form" onSubmit={lendMoney}>
        <h3>Record money lent</h3>
        <label>Borrower name<input name="person_name" value={lentForm.person_name} onChange={changeLentForm} maxLength="100" required /></label>
        <label>Purpose (optional)<input name="purpose" value={lentForm.purpose} onChange={changeLentForm} maxLength="200" /></label>
        <label>Amount lent<input type="text" name="amount" value={lentForm.amount} onChange={changeLentForm} required {...AMOUNT_PROPS} /></label>
        <label>Date lent<input type="date" name="lent_on" value={lentForm.lent_on} onChange={changeLentForm} required /></label>
        <label>Expected repayment date (optional)<input type="date" name="due_date" value={lentForm.due_date} onChange={changeLentForm} /></label>
        <label>Payment method<select name="payment_method" value={lentForm.payment_method} onChange={changeLentForm}>{METHODS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <p className="bb-rec-help">The amount lent is recorded as an expense. Repayments are recorded as income; principal is not treated as interest.</p>
        <button className="bb-primary" disabled={busy}>{busy ? 'Saving…' : 'Record money lent'}</button>
      </form>

      <div className="bb-debt-list">
        <h3>Lent balances</h3>
        {lentMoney === null && (loadError
          ? <button className="ghost" type="button" onClick={load}>Try loading again</button>
          : <p role="status">Loading lent balances…</p>)}
        {lentMoney?.length === 0 && <p>You haven't recorded any money lent.</p>}
        {lentMoney?.map((loan) => {
          const progress = Number(loan.amount) > 0
            ? Math.max(0, Math.min(100, (1 - Number(loan.outstanding_balance) / Number(loan.amount)) * 100))
            : 0;
          const repayment = repayments[loan.id] || emptyRepayment();
          return <article className="card bb-debt-card" key={loan.id}>
            <div className="bb-debt-heading">
              <div><h3>{loan.person_name}</h3><small>{loan.purpose || 'Personal loan'} · Lent {loan.lent_on}</small></div>
              <span className={`bb-rec-status ${Number(loan.outstanding_balance) === 0 ? '' : 'due'}`}>
                {Number(loan.outstanding_balance) === 0 ? 'Repaid' : 'Outstanding'}
              </span>
            </div>
            <div className="bb-debt-balances">
              <div><small>Still owed</small><strong>{money(loan.outstanding_balance)}</strong></div>
              <div><small>Amount lent</small><strong>{money(loan.amount)}</strong></div>
              {loan.due_date && <div><small>Expected by</small><strong>{loan.due_date}</strong></div>}
            </div>
            <div className="bb-debt-progress" role="progressbar" aria-label={`${loan.person_name} repaid`} aria-valuemin="0" aria-valuemax="100" aria-valuenow={Math.round(progress)}><span style={{ width: `${progress}%` }} /></div>
            {Number(loan.outstanding_balance) > 0 && <form className="bb-debt-payment" onSubmit={(event) => { event.preventDefault(); recordRepayment(loan); }}>
              <h4>Record repayment</h4>
              <label>Amount<input type="text" inputMode="decimal" pattern="[0-9]+(\\.[0-9]{1,2})?" title="Enter an amount like 1500 or 1500.50" value={repayment.amount} onChange={(event) => changeRepayment(loan.id, 'amount', event.target.value)} required /></label>
              <label>Received on<input type="date" value={repayment.received_on} onChange={(event) => changeRepayment(loan.id, 'received_on', event.target.value)} required /></label>
              <label>Payment method<select value={repayment.payment_method} onChange={(event) => changeRepayment(loan.id, 'payment_method', event.target.value)}>{METHODS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
              <button className="bb-primary" disabled={busy}>{busy ? 'Saving…' : 'Record repayment'}</button>
            </form>}
            <div className="bb-debt-history">
              <h4>Repayment history</h4>
              {loan.repayments.length ? <ul>{loan.repayments.map((item) => <li key={item.id}><span>{item.received_on}</span><strong>{money(item.amount)}</strong><Link to="/transactions">View transactions</Link></li>)}</ul> : <p>No repayments recorded yet.</p>}
            </div>
            <div className="bb-debt-actions">
              <Link className="bb-text-link" to="/transactions">View disbursement</Link>
              <button type="button" className="ghost bb-debt-delete" disabled={busy} onClick={() => deleteLentMoney(loan)}>Delete loan</button>
            </div>
          </article>;
        })}
      </div>
    </section>
  </>;
}
