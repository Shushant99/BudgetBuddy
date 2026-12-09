import { money } from '../utils';

const n = (v) => Number(v) || 0;
const monthLabel = (v) => new Date(`${v}T00:00:00`).toLocaleDateString('en-IN', { month: 'short', year: '2-digit' });
const rate = (v) => v == null ? '—' : `${Number(v).toLocaleString('en-IN')}%`;
export default function PremiumInsights({ insights }) {
  if (!insights) return null;
  const history = insights.history || [];
  const max = Math.max(1, ...history.flatMap((m) => [n(m.income), n(m.expenses), n(m.savings)]));
  const after = n(insights.balance_after_bills);
  return <section className="panel bb-panel bb-premium-lab">
    <div className="bb-panel-head"><div><p className="bb-kicker"><i /> PREMIUM INTELLIGENCE</p><h2>Plan ahead with confidence.</h2><small>Based on your recorded income, expenses and bill schedules</small></div><span className="bb-rec-status">✦ Premium</span></div>
    <div className="bb-premium-metrics"><div><small>Recorded savings rate</small><strong>{rate(insights.recorded_savings_rate)}</strong><small>This month's goal contributions / income</small></div><div><small>Expense-to-income ratio</small><strong>{rate(insights.expense_ratio)}</strong><small>This month, to date</small></div></div>
    <h3>Four-month money trends</h3><p className="bb-rec-help">Three completed months and the current month to date. Bars share the same scale.</p>
    <div className="bb-trends-legend"><span><i className="bb-dot in" /> Income</span><span><i className="bb-dot out" /> Expenses</span><span><i className="bb-dot save" /> Savings</span></div>
    <div className="bb-trends">{history.map((m) => <div className="bb-trend-month" key={m.month}><strong>{monthLabel(m.month)} {m.partial && <small>MTD</small>}</strong>{[['income', 'in'], ['expenses', 'out'], ['savings', 'save']].map(([key, tone]) => <div className="bb-trend-line" key={key}><div className={`bb-progress ${tone}`} role="img" aria-label={`${key}: ${money(m[key])}`}><span style={{ width: `${n(m[key]) / max * 100}%` }} /></div><small>{money(m[key])}</small></div>)}</div>)}</div>
    <div className="bb-bill-forecast"><div><p className="bb-kicker"><i /> 30-DAY BILL FORECAST</p><h3>Balance after scheduled bills</h3><strong className={after < 0 ? 'bb-forecast-negative' : ''}>{money(after)}</strong><p>{after < 0 ? 'Your current balance may not cover these scheduled payments.' : 'Estimated balance after overdue bills and those due through the next 30 days.'}</p></div><div className="bb-forecast-lines"><span>Overdue <b>{money(insights.overdue)}</b></span><span>Due today + next 30 days <b>{money(insights.due_next_30_days)}</b></span></div></div>
    <p className="bb-rec-foot">This scheduled-bill estimate is separate from the dashboard's 90-day trend forecast. It excludes future income, unscheduled expenses and separate budget reservations. Ratios are unavailable if no income is recorded this month.</p>
  </section>;
}
