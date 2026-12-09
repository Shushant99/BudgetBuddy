import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, errorMessages } from '../api';
import { fmtDate, money } from '../utils';

export default function RecurringPayments({ onChange, premium }) {
  const [data, setData] = useState(null);
  const [selected, setSelected] = useState({});
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const load = useCallback(async () => {
    const result = await api('/recurring-payments/');
    setData(result); setSelected({});
  }, []);
  useEffect(() => {
    let cancelled = false;
    api('/recurring-payments/')
      .then((result) => {
        if (!cancelled) {
          setData(result);
          setSelected({});
        }
      })
      .catch((e) => {
        if (!cancelled) setError(errorMessages(e)[0]);
      });
    return () => { cancelled = true; };
  }, []);
  const act = async (item, remove = false) => {
    if (busy !== null) return;
    if (remove && !window.confirm(`Stop recurring payments for ${item.name}? Existing expenses will be kept.`)) return;
    setBusy(item.id); setError(''); setMessage('');
    try {
      await api(`/recurring-payments/${item.id}/${remove ? '' : 'pay/'}`, remove ? { method: 'DELETE' } : { method: 'POST', body: { expected_due: item.next_due } });
      setMessage(remove ? 'Schedule removed. Previous expenses are unchanged.' : 'Payment recorded and next due date advanced.');
    } catch (e) { setError(errorMessages(e)[0]); }
    try { await load(); await onChange(); } catch (e) { setError(errorMessages(e)[0]); }
    finally { setBusy(null); }
  };
  const items = data?.results || [];
  const due = items.filter((p) => p.next_due <= data?.today).length;
  return <section id="recurring-payments" className="panel bb-panel bb-recurring">
    <div className="bb-panel-head"><div><h2>Recurring payments</h2><small>Rent, subscriptions, EMIs and regular bills</small></div><Link className="bb-text-link" to="/add-record?record_type=expense&recurring=1">+ Add payment</Link></div>
    {error && <p className="alert error" role="alert">{error} <button type="button" className="ghost" onClick={() => { setError(''); load().catch((e) => setError(errorMessages(e)[0])); }}>Refresh</button></p>}
    {message && <p className="bb-rec-help" role="status">{message}</p>}
    {data && <div className="bb-rec-summary"><span><strong>{items.length}</strong> active schedules</span><span><strong>{due}</strong> due / overdue schedules</span></div>}
    {!data ? (!error && <p>Loading recurring payments…</p>) : !items.length ? <div className="bb-empty"><span aria-hidden="true">↻</span><p>No recurring payments yet.</p><Link className="bb-text-link" to="/add-record?record_type=expense&recurring=1">Set up your first bill →</Link></div> : <div className="bb-rec-list">{items.map((p) => {
      const isDue = p.next_due <= data.today;
      const overdue = p.next_due < data.today;
      const checked = selected[p.id] === p.next_due;
      return <article className="bb-rec-item" key={p.id}>
        <div className="bb-rec-top"><span className="bb-stat-icon" aria-hidden="true">↻</span><div className="bb-rec-name"><strong>{p.name}</strong><small>{p.frequency_label} · {p.method_label}</small></div><strong className="bb-rec-amount">{money(p.amount)}</strong></div>
        <div className="bb-rec-meta"><span className={`bb-rec-status ${overdue ? 'late' : isDue ? 'due' : ''}`}>{overdue ? 'Overdue' : isDue ? 'Due today' : 'Upcoming'}</span><span>Due {fmtDate(p.next_due)}</span></div>
        {p.last_paid_on && <small>Last recorded {fmtDate(p.last_paid_on)}</small>}
        <div className="bb-rec-actions"><label className="bb-rec-check"><input type="checkbox" checked={checked} disabled={!isDue || busy !== null} onChange={(e) => setSelected((prev) => ({ ...prev, [p.id]: e.target.checked ? p.next_due : null }))} />I've paid this bill</label><button type="button" className="bb-primary" disabled={!checked || !isDue || busy !== null} onClick={() => act(p)}>{busy === p.id ? 'Updating…' : 'Record payment'}</button><button type="button" className="ghost bb-rec-remove" disabled={busy !== null} onClick={() => act(p, true)} aria-label={`Stop ${p.name} recurring schedule`}>Stop</button></div>
      </article>;
    })}</div>}
    <p className="bb-rec-foot">Confirm one due occurrence at a time. Payments are recorded, never automatically charged. {premium ? 'Premium reminders appear in notifications (and email if enabled).' : 'Premium adds bill reminders and a 30-day forecast.'}</p>
  </section>;
}
