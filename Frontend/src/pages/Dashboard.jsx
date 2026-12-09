import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, errorMessages } from '../api';
import { money } from '../utils';
import TransactionRow from '../components/TransactionRow';
import BudgetDonut from '../components/BudgetDonut';
import MoneyDonut from '../components/MoneyDonut';
import BudgetChecklist from '../components/BudgetChecklist';
import AlertStrip from '../components/AlertStrip';
import RecurringPayments from '../components/RecurringPayments';
import PremiumInsights from '../components/PremiumInsights';

const number = (value) => Number(value) || 0;
const clamp = (value) => Math.max(0, Math.min(100, number(value)));

function Stat({ label, value, note, icon, tone }) {
  return <article className="bb-stat"><div className="bb-stat-head"><span>{label}</span><span className={`bb-stat-icon ${tone}`} aria-hidden="true">{icon}</span></div><strong>{money(value)}</strong><small>{note}</small></article>;
}
function PanelHead({ title, subtitle, to, action }) {
  return <div className="bb-panel-head"><div><h2>{title}</h2>{subtitle && <small>{subtitle}</small>}</div>{to && <Link className="bb-text-link" to={to}>{action} <span aria-hidden="true">→</span></Link>}</div>;
}
function Empty({ text, to, action }) {
  return <div className="bb-empty"><span aria-hidden="true">✳</span><p>{text}</p>{to && <Link className="bb-text-link" to={to}>{action} →</Link>}</div>;
}
function Bar({ percent, tone = '', label }) {
  return <div className={`bb-progress ${tone}`} role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(clamp(percent))}><span style={{ width: `${clamp(percent)}%` }} /></div>;
}
function CashFlow({ data }) {
  const entries = [
    ['Income', data.monthly_income, 'in'], ['Expenses', data.monthly_expenses, 'out'], ['Savings contributions', data.monthly_savings, 'save'],
  ];
  const max = Math.max(1, ...entries.map(([, value]) => number(value)));
  return <section className="panel bb-panel bb-flow"><PanelHead title="Monthly cash flow" subtitle="Income, expenses and savings this month" to="/reports" action="Reports" />
    <div className="bb-flow-rows">{entries.map(([label, value, tone]) => <div className="bb-flow-row" key={label}><div><span><i className={`bb-dot ${tone}`} />{label}</span><strong>{money(value)}</strong></div><Bar label={`${label}, relative to largest monthly amount`} percent={number(value) / max * 100} tone={tone} /></div>)}</div>
    <div className="bb-flow-footer"><span>Net movement this month<small>Income minus expenses and savings</small></span><strong className={number(data.monthly_income) - number(data.monthly_expenses) - number(data.monthly_savings) < 0 ? 'minus' : 'plus'}>{money(number(data.monthly_income) - number(data.monthly_expenses) - number(data.monthly_savings))}</strong></div>
  </section>;
}
function CashFlowForecast({ forecast }) {
  if (!forecast) return null;
  const max = Math.max(1, ...forecast.periods.flatMap((period) => [
    number(period.income), number(period.expenses), number(period.savings),
  ]));
  return <section className="panel bb-panel bb-cash-forecast">
    <PanelHead title="90-day cash-flow forecast" subtitle="Three 30-day estimates from your last three completed months" />
    <div className="bb-forecast-summary">
      <div><small>Current available balance</small><strong>{money(forecast.current_balance)}</strong></div>
      <div><small>Estimated balance after 90 days</small><strong className={number(forecast.ending_balance) < 0 ? 'minus' : ''}>{money(forecast.ending_balance)}</strong></div>
    </div>
    <div className="bb-forecast-periods">{forecast.periods.map((period) => <article className="bb-forecast-period" key={period.start_day}>
      <div className="bb-forecast-period-head"><strong>Days {period.start_day}–{period.end_day}</strong><span>Balance {money(period.projected_balance)}</span></div>
      {[
        ['Income', period.income, 'in'],
        ['Expenses', period.expenses, 'out'],
        ['Savings contributions', period.savings, 'save'],
      ].map(([label, value, tone]) => <div className="bb-forecast-line" key={label}>
        <div><span>{label}</span><strong>{money(value)}</strong></div>
        <Bar label={`${label} forecast for days ${period.start_day} to ${period.end_day}`} percent={number(value) / max * 100} tone={tone} />
      </div>)}
    </article>)}</div>
    {!forecast.has_history && <p className="bb-rec-help">Add income, expenses or savings contributions to build a personalized forecast.</p>}
    <p className="bb-rec-foot">An estimate based on your recorded activity in the last three completed months. Scheduled payments are shown separately below and are not deducted again.</p>
  </section>;
}
export default function Dashboard() {
  const [d, setD] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [noticeError, setNoticeError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const load = useCallback(async () => { const data = await api('/dashboard/'); setD(data); }, []);
  const refresh = useCallback(async () => {
    setError(''); setLoading(true);
    try { await load(); } catch (e) { setError(errorMessages(e)[0]); } finally { setLoading(false); }
  }, [load]);
  useEffect(() => {
    let cancelled = false;
    api('/dashboard/')
      .then((data) => { if (!cancelled) setD(data); })
      .catch((e) => { if (!cancelled) setError(errorMessages(e)[0]); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, []);
  const requestPremium = async () => {
    setBusy(true); setNotice(''); setNoticeError(false);
    try {
      const res = await api('/premium-request/', { method: 'POST' });
      setNotice(res?.detail || 'Your request has been submitted.');
      setD((previous) => ({ ...previous, upgrade_status: 'pending' }));
    } catch (e) { setNoticeError(true); setNotice(errorMessages(e)[0]); } finally { setBusy(false); }
  };
  const date = new Date();
  const month = date.toLocaleDateString('en-IN', { month: 'long', year: 'numeric' });
  return <div className="bb-dashboard">
    <header className="bb-dash-header"><div><p className="bb-kicker"><i /> YOUR FINANCIAL WORKSPACE</p><h1>{d?.first_name ? `Welcome, ${d.first_name}.` : 'Your overview.'}</h1><p>A little more clarity, a little more control.</p></div><div className="bb-header-actions"><span className="bb-month">{month}</span><Link className="btn bb-primary" to="/add-record"><span aria-hidden="true">＋</span> Add record</Link></div></header>
    <AlertStrip />
    {error && <div className="alert error" role="alert">{error} <button className="ghost" onClick={refresh} disabled={loading}>Try again</button></div>}
    {notice && <p className={`alert ${noticeError ? 'error' : 'info'}`} role={noticeError ? 'alert' : 'status'}>{notice}</p>}
    {!d ? (loading && <section className="panel bb-loading" role="status"><span className="bb-spinner" />Loading your financial overview…</section>) : <>
      <section className="bb-overview" aria-label="Monthly financial summary">
        <article className="bb-balance"><div className="bb-balance-top"><span>AVAILABLE BALANCE</span><span className="bb-balance-badge">{d.is_premium ? '✦ Premium' : 'Personal'}</span></div><strong className="bb-balance-value">{money(d.monthly_balance)}</strong><p>{number(d.carried_over) !== 0 ? `Includes ${money(d.carried_over)} carried over` : 'Your balance after expenses and savings contributions'}</p><div className="bb-balance-bottom"><div><small>Free to use after budgets</small><strong>{money(d.allocation?.free)}</strong></div><Link to="/transactions">View activity <span aria-hidden="true">↗</span></Link></div></article>
        <div className="bb-stat-grid"><Stat label="Money in" value={d.monthly_income} note="Income this month" icon="↗" tone="in" /><Stat label="Money out" value={d.monthly_expenses} note="Expenses this month" icon="↘" tone="out" /><Stat label="Saved this month" value={d.monthly_savings} note={`${money(d.total_saved)} saved in total`} icon="✳" tone="save" /><Stat label="Budget set aside" value={d.budget_total} note={`${d.budgets_over || 0} over budget`} icon="◎" tone="budget" /></div>
      </section>
      <div className="bb-section-label"><h2>Make your next move.</h2><span>QUICK ACTIONS</span></div>
      <nav className="bb-quick-actions" aria-label="Quick actions">
        {[["/add-record?record_type=income", '↗', 'Add income', 'Record money received'], ["/add-record?record_type=expense", '↘', 'Add expense', 'Track what you spend'], ["/add-record?record_type=budget", '◎', 'Set a budget', 'Plan your spending'], ["/savings-goals", '✳', 'Savings goals', 'Build your future']].map(([to, icon, label, detail]) => <Link key={to} to={to}><span className="bb-quick-icon" aria-hidden="true">{icon}</span><span><strong>{label}</strong><small>{detail}</small></span><span className="bb-quick-arrow" aria-hidden="true">→</span></Link>)}
      </nav>
      <div className="bb-dashboard-grid">
        <div className="bb-dash-main">
          <CashFlow data={d} />
          <CashFlowForecast forecast={d.cash_flow_forecast} />
          <RecurringPayments onChange={load} premium={d.is_premium} />
          {d.is_premium && <PremiumInsights insights={d.premium_insights} />}
          <section className="panel bb-panel bb-transactions"><PanelHead title="Recent transactions" subtitle="Your latest financial activity" to="/transactions" action="View all" />{d.transactions?.length ? d.transactions.map((t) => <TransactionRow key={`${t.kind}-${t.id}`} t={t} />) : <Empty text="Add an income or expense to see your activity." to="/add-record" action="Add a record" />}</section>
          <section className="panel bb-panel"><PanelHead title="Active budgets" subtitle="Keep your spending on track" to="/add-record?record_type=budget" action="Add budget" />{d.budgets?.length ? <div className="bb-list">{d.budgets.map((b) => { const pct = number(b.amount) > 0 ? Math.round(number(b.spent) / number(b.amount) * 100) : number(b.percent); return <div className="bb-list-item" key={b.id}><div><strong>{b.category}</strong><span className={pct > 100 ? 'minus' : ''}>{pct}% used</span></div><Bar label={`${b.category} budget used`} percent={pct} tone={pct > 100 ? 'danger' : pct >= 75 ? 'out' : 'in'} /><small>{money(b.spent)} of {money(b.amount)}</small></div>; })}</div> : <Empty text="No active budgets yet." to="/add-record?record_type=budget" action="Create a budget" />}</section>
          <section className="panel bb-panel"><PanelHead title="Savings goals" subtitle="Small steps toward something bigger" to="/savings-goals" action="Manage goals" />{d.goals?.length ? <div className="bb-list">{d.goals.map((g) => <div className="bb-list-item" key={g.id}><div><strong>{g.name}</strong><span>{Math.round(number(g.percent))}%</span></div><Bar label={`${g.name} savings progress`} percent={g.percent} tone="save" /><small>{money(g.current_amount)} / {money(g.target_amount)}</small></div>)}</div> : <Empty text="Your active savings goals will appear here." to="/savings-goals" action="Create a goal" />}</section>
          <section className="panel bb-panel bb-insights"><PanelHead title="Money insights" subtitle="Understand where your expenses go" />{d.is_premium ? (d.category_spending?.length ? <div className="bb-list">{d.category_spending.map((c) => <div className="bb-list-item" key={c.label}><div><strong>{c.label}</strong><span>{money(c.amount)}</span></div><Bar label={`${c.label}, relative to highest spending category`} percent={c.percent} tone="in" /></div>)}</div> : <Empty text="Add expenses to see this month's breakdown." />) : d.upgrade_status === 'pending' ? <div className="bb-premium"><span aria-hidden="true">✦</span><div><strong>Request under review</strong><p>Your Premium request is awaiting review.</p></div></div> : <div className="bb-premium"><span aria-hidden="true">✦</span><div><strong>See the bigger picture.</strong><p>Premium unlocks spending trends, savings and expense ratios, a 30-day bill forecast, category insights and recurring bill reminders.</p>{d.upgrade_status === 'rejected' && <small>Your previous request was declined.</small>}<button className="bb-primary" disabled={busy} onClick={requestPremium}>{busy ? 'Submitting…' : 'Request an upgrade'}</button></div></div>}</section>
        </div>
        <aside className="bb-dash-aside" aria-label="Budget and allocation details"><MoneyDonut allocation={d.allocation} carriedOver={d.carried_over} /><BudgetChecklist items={d.budget_checklist} onChange={load} /><BudgetDonut total={d.budget_total} spent={d.budget_spent} overCount={d.budgets_over} /></aside>
      </div>
      <footer className="bb-dash-footer"><span>budgetbuddy.</span><span>Spend with intention. Save with confidence.</span></footer>
    </>}
  </div>;
}
