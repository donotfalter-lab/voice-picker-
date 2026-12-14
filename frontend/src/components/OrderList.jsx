// Orders to pick. Open -> Start (creates the pick tasks). Picking -> Resume
// (tasks already exist, so skip /start and go straight to next-task).
export default function OrderList({ orders, onStart, onResume, busy }) {
  if (orders.length === 0) return <p className="muted">No orders.</p>

  return (
    <ul className="order-list">
      {orders.map((o) => (
        <li key={o.id} className="order-row">
          <div>
            <div className="order-number">{o.order_number}</div>
            <div className="muted">
              {o.customer} · {o.line_count} lines
            </div>
          </div>
          <span className={`status status-${o.status}`}>{o.status}</span>
          {o.status === 'open' && (
            <button className="big-button" disabled={busy} onClick={() => onStart(o)}>
              Start
            </button>
          )}
          {o.status === 'picking' && (
            <button className="big-button" disabled={busy} onClick={() => onResume(o)}>
              Resume
            </button>
          )}
          {o.status === 'complete' && <span className="done-mark">Done</span>}
        </li>
      ))}
    </ul>
  )
}
