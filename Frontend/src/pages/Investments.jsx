import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, errorMessages } from '../api';
import { money } from '../utils';

const TYPES = [
  ['stock', 'Stock'], ['mutual_fund', 'Mutual fund'], ['etf', 'ETF'],
  ['bond', 'Bond'], ['crypto', 'Crypto'], ['other', 'Other'],
];
const METHODS = [
  ['unspecified', 'Not specified'], ['upi', 'UPI'], ['cash', 'Cash'],
  ['debit_card', 'Debit card'], ['credit_card', 'Credit card'],
  ['bank_transfer', 'Bank transfer'], ['auto_debit', 'Auto-debit'], ['other', 'Other'],
];
const today = () => {
  const date = new Date();
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
};
const emptyInvestment = () => ({ name: '', ticker: '', asset_type: 'other', current_price: '' });
const emptyTrade = () => ({ side: 'buy', units: '', unit_price: '', traded_on: today(), payment_method: 'unspecified' });
const AMOUNT_PROPS = {
  inputMode: 'decimal',
  autoComplete: 'off',
  pattern: '[0-9]+(\\.[0-9]{1,4})?',
  title: 'Enter a positive amount, up to 4 decimal places',
};
const UNITS_PROPS = {
  inputMode: 'decimal',
  autoComplete: 'off',
  pattern: '[0-9]+(\\.[0-9]{1,8})?',
  title: 'Enter a positive quantity, up to 8 decimal places',
};

export default function Investments() {
  const [investments, setInvestments] = useState(null);
  const [form, setForm] = useState(emptyInvestment);
  const [trades, setTrades] = useState({});
  const [prices, setPrices] = useState({});
  const [message, setMessage] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [busy, setBusy] = useState(false);

  const fetchInvestments = useCallback(() => api('/investments/'), []);
  const load = useCallback(async () => {
    try {
      setInvestments(await fetchInvestments());
      setLoadError('');
    } catch (error) {
      const text = errorMessages(error).join(' ');
      setLoadError(text);
      setMessage({ type: 'error', text });
    }
  }, [fetchInvestments]);
  useEffect(() => {
    let cancelled = false;
    fetchInvestments()
      .then((rows) => { if (!cancelled) setInvestments(rows); })
      .catch((error) => {
        if (!cancelled) {
          const text = errorMessages(error).join(' ');
          setLoadError(text);
          setMessage({ type: 'error', text });
        }
      });
    return () => { cancelled = true; };
  }, [fetchInvestments]);

  const saveInvestment = async (event) => {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setMessage(null);
    const body = { ...form };
    if (!body.current_price) delete body.current_price;
    try {
      await api('/investments/', { method: 'POST', body });
      setForm(emptyInvestment());
      setMessage({ type: 'info', text: 'Investment added.' });
      await load();
    } catch (error) {
      setMessage({ type: 'error', text: errorMessages(error).join(' ') });
    } finally {
      setBusy(false);
    }
  };

  const recordTrade = async (investment) => {
    if (busy) return;
    setBusy(true);
    setMessage(null);
    try {
      await api(`/investments/${investment.id}/trades/`, {
        method: 'POST',
        body: trades[investment.id] || emptyTrade(),
      });
      setTrades((previous) => ({ ...previous, [investment.id]: emptyTrade() }));
      setMessage({ type: 'info', text: 'Trade recorded and added to your transactions.' });
      await load();
    } catch (error) {
      setMessage({ type: 'error', text: errorMessages(error).join(' ') });
    } finally {
      setBusy(false);
    }
  };

  const updateMarketPrice = async (investment) => {
    if (busy) return;
    setBusy(true);
    setMessage(null);
    try {
      await api(`/investments/${investment.id}/`, {
        method: 'PATCH',
        body: { current_price: prices[investment.id] ?? investment.current_price },
      });
      setMessage({ type: 'info', text: 'Market price updated.' });
      await load();
    } catch (error) {
      setMessage({ type: 'error', text: errorMessages(error).join(' ') });
    } finally {
      setBusy(false);
    }
  };

  const deleteInvestment = async (investment) => {
    if (busy || !window.confirm(`Delete ${investment.name}?`)) return;
    setBusy(true);
    setMessage(null);
    try {
      await api(`/investments/${investment.id}/`, { method: 'DELETE' });
      setMessage({ type: 'info', text: 'Investment deleted.' });
      await load();
    } catch (error) {
      setMessage({ type: 'error', text: errorMessages(error).join(' ') });
    } finally {
      setBusy(false);
    }
  };

  const updateTrade = (investmentId, name, value) => {
    setTrades((previous) => ({
      ...previous,
      [investmentId]: { ...emptyTrade(), ...previous[investmentId], [name]: value },
    }));
  };
  const label = (value) => TYPES.find(([key]) => key === value)?.[1] || value;

  const totals = (investments || []).reduce((result, investment) => ({
    value: result.value + Number(investment.market_value),
    cost: result.cost + Number(investment.cost_basis),
    realized: result.realized + investment.trades.reduce((sum, trade) => sum + Number(trade.realized_gain), 0),
  }), { value: 0, cost: 0, realized: 0 });

  return <>
    <header className="bb-dash-header">
      <div><p className="bb-kicker"><i /> YOUR FINANCIAL WORKSPACE</p><h1>Investments</h1><p>Track holdings, trades and portfolio performance.</p></div>
    </header>
    {message && <p className={`alert ${message.type}`} role={message.type === 'error' ? 'alert' : 'status'}>{message.text}</p>}

    <section className="bb-investment-summary" aria-label="Portfolio summary">
      <article><small>Market value</small><strong>{money(totals.value)}</strong></article>
      <article><small>Cost basis</small><strong>{money(totals.cost)}</strong></article>
      <article><small>Unrealized gain / loss</small><strong className={totals.value - totals.cost < 0 ? 'minus' : 'plus'}>{money(totals.value - totals.cost)}</strong></article>
      <article><small>Realized gain / loss</small><strong className={totals.realized < 0 ? 'minus' : 'plus'}>{money(totals.realized)}</strong></article>
    </section>

    <form className="card form bb-record-form bb-investment-form" onSubmit={saveInvestment}>
      <h2>Add an investment</h2>
      <label>Investment name<input name="name" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} maxLength="100" required /></label>
      <label>Ticker (optional)<input name="ticker" value={form.ticker} onChange={(event) => setForm({ ...form, ticker: event.target.value.toUpperCase() })} maxLength="20" /></label>
      <label>Type<select name="asset_type" value={form.asset_type} onChange={(event) => setForm({ ...form, asset_type: event.target.value })}>{TYPES.map(([value, name]) => <option key={value} value={value}>{name}</option>)}</select></label>
      <label>Current price per unit (optional)<input type="text" name="current_price" value={form.current_price} onChange={(event) => setForm({ ...form, current_price: event.target.value })} {...AMOUNT_PROPS} /></label>
      <p className="bb-rec-help">Prices are entered manually; no broker or market data is connected. Buy trades are expenses and sell proceeds are income.</p>
      <button className="bb-primary" disabled={busy}>{busy ? 'Saving…' : 'Add investment'}</button>
    </form>

    <section className="bb-investment-list" aria-label="Investment holdings">
      <h2>Your holdings</h2>
      {investments === null && (loadError
        ? <button className="ghost" type="button" onClick={load}>Try loading again</button>
        : <p role="status">Loading investments…</p>)}
      {investments?.length === 0 && <p>No investments added yet.</p>}
      {investments?.map((investment) => {
        const trade = trades[investment.id] || emptyTrade();
        const price = prices[investment.id] ?? investment.current_price;
        return <article className="card bb-investment-card" key={investment.id}>
          <div className="bb-investment-heading">
            <div><h3>{investment.name}</h3><small>{label(investment.asset_type)}{investment.ticker ? ` · ${investment.ticker}` : ''}</small></div>
            <strong>{money(investment.market_value)}</strong>
          </div>
          <div className="bb-investment-metrics">
            <span>Units <strong>{Number(investment.held_units).toLocaleString('en-IN', { maximumFractionDigits: 8 })}</strong></span>
            <span>Average cost <strong>{money(investment.held_units ? Number(investment.cost_basis) / Number(investment.held_units) : 0)}</strong></span>
            <span>Current price <strong>{money(investment.current_price)}</strong></span>
            <span>Unrealized <strong className={Number(investment.unrealized_gain) < 0 ? 'minus' : 'plus'}>{money(investment.unrealized_gain)}</strong></span>
          </div>
          <div className="bb-investment-price">
            <label>Update market price<input type="text" inputMode="decimal" pattern="[0-9]+(\\.[0-9]{1,4})?" title="Enter a price up to 4 decimal places" value={price} onChange={(event) => setPrices({ ...prices, [investment.id]: event.target.value })} /></label>
            <button type="button" className="ghost" disabled={busy} onClick={() => updateMarketPrice(investment)}>Update price</button>
          </div>
          <form className="bb-investment-trade" onSubmit={(event) => { event.preventDefault(); recordTrade(investment); }}>
            <h4>Record a trade</h4>
            <label>Action<select value={trade.side} onChange={(event) => updateTrade(investment.id, 'side', event.target.value)}><option value="buy">Buy</option><option value="sell">Sell</option></select></label>
            <label>Units<input type="text" value={trade.units} onChange={(event) => updateTrade(investment.id, 'units', event.target.value)} required {...UNITS_PROPS} /></label>
            <label>Price per unit<input type="text" value={trade.unit_price} onChange={(event) => updateTrade(investment.id, 'unit_price', event.target.value)} required {...AMOUNT_PROPS} /></label>
            <label>Trade date<input type="date" value={trade.traded_on} onChange={(event) => updateTrade(investment.id, 'traded_on', event.target.value)} required /></label>
            <label>Payment method<select value={trade.payment_method} onChange={(event) => updateTrade(investment.id, 'payment_method', event.target.value)}>{METHODS.map(([value, name]) => <option key={value} value={value}>{name}</option>)}</select></label>
            <button className="bb-primary" disabled={busy}>{busy ? 'Saving…' : 'Save trade'}</button>
          </form>
          <div className="bb-investment-history">
            <h4>Trade history</h4>
            {investment.trades.length ? <ul>{[...investment.trades].reverse().map((item) => <li key={item.id}>
              <span>{item.traded_on} · {item.side} {Number(item.units).toLocaleString('en-IN', { maximumFractionDigits: 8 })}</span>
              <strong>{money(item.total_amount)}</strong>
              {item.side === 'sell' && <small className={Number(item.realized_gain) < 0 ? 'minus' : 'plus'}>Realized {money(item.realized_gain)}</small>}
              <Link to="/transactions">View transaction</Link>
            </li>)}</ul> : <p>No trades recorded yet.</p>}
          </div>
          {investment.trades.length === 0 && <button type="button" className="ghost bb-debt-delete" disabled={busy} onClick={() => deleteInvestment(investment)}>Delete investment</button>}
        </article>;
      })}
    </section>
  </>;
}
