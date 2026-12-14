// Stand-in for the printed labels on real racks: each pick slot's code,
// check digit and what the system thinks is there (from GET /inventory).
// This is the ONLY place the screen shows check digits.
export default function ShelfLabels({ slots, currentCode }) {
  const pickSlots = slots.filter((s) => s.slot_type === 'pick')

  return (
    <section className="shelf-labels">
      <h2>Shelf labels</h2>
      <ul>
        {pickSlots.map((s) => (
          <li
            key={s.code}
            className={`label ${s.code === currentCode ? 'label-current' : ''} ${
              s.quantity === 0 ? 'label-empty' : ''
            }`}
          >
            <span className="label-code">{s.code}</span>
            <span className="label-digit">{s.check_digit}</span>
            <span className="label-item">{s.name}</span>
            <span className="label-qty">{s.quantity}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}
