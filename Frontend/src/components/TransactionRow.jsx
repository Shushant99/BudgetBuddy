import { fmtDate, money } from '../utils';

export default function TransactionRow({ t, onEdit, onDelete, busy = false, selected = false, onSelect }) {
  const incoming = t.kind === 'income';
  return (
    <article className="row">
      {onSelect && <input
        className="transaction-select"
        type="checkbox"
        checked={selected}
        disabled={busy}
        aria-label={`Select ${t.title}`}
        onChange={(event) => onSelect(t.id, event.target.checked)}
      />}
      <span className={`pill ${t.kind}`}>{t.kind}</span>
      <span className="grow">
        <strong>{t.title}</strong>
        <small>{t.detail} · {fmtDate(t.date)}</small>
        {t.tags?.length > 0 && <span className="transaction-tags" aria-label="Tags" role="list">
          {t.tags.map((tag) => <span key={tag} role="listitem">{tag}</span>)}
        </span>}
      </span>
      <strong className={incoming ? 'plus' : 'minus'}>
        {incoming ? '+' : '−'}{money(t.amount)}
      </strong>
      {(onEdit || onDelete) && <div className="transaction-row-actions">
        {onEdit && <button type="button" className="ghost" disabled={busy} onClick={() => onEdit(t)}>Edit</button>}
        {onDelete && <button type="button" className="ghost" disabled={busy} onClick={() => onDelete(t)}>Delete</button>}
      </div>}
    </article>
  );
}