import { sayLocation } from '../pickFlow.js'

// The stop the picker is heading to. No check digit here: the API never
// sends it with the task, and the picker reads it off the shelf label.
export default function CurrentPick({ task, picksLeft, orderedQty }) {
  if (!task) return null
  const reduced = orderedQty && orderedQty > task.qty_requested

  return (
    <section className="current-pick">
      <div className="location-code">{task.code}</div>
      <div className="location-words">
        {sayLocation(task)} · {task.zone}
      </div>
      <div className="pick-qty">
        Pick {task.qty_requested} {task.unit}
      </div>
      {reduced && (
        <div className="reduced">
          {orderedQty} ordered, slot only had {task.qty_requested}
        </div>
      )}
      <div className="item-name">{task.name}</div>
      <div className="muted">
        SKU {task.sku} · {picksLeft} {picksLeft === 1 ? 'pick' : 'picks'} left
      </div>
    </section>
  )
}
