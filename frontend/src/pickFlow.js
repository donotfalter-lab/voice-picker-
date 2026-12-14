// The pick flow as a state machine, plus the words Nova says.
//
// Steps:
//   choosing_order
//     -> waiting_for_check_digit   (Nova: "Aisle A 1, bay 2, level 1")
//     -> waiting_for_quantity      (Nova: "Pick 5 box")
//     -> confirming_short          (only if fewer than asked: "You said 2 of 3. Is that a short?")
//     -> next stop (waiting_for_check_digit) or order_complete
//
// The reducer is pure: it never calls the API. App.jsx calls the API, then
// dispatches what happened. That keeps every screen change in one place.

// ---- Nova's wording (later this text is spoken out loud) -------------------

// "A03" -> "A 3": a letter and a plain number is how you'd say it on the floor.
function sayAisle(aisle) {
  const match = /^([A-Z]+)0*(\d+)$/.exec(aisle)
  return match ? `${match[1]} ${match[2]}` : aisle
}

export const sayLocation = (task) =>
  `Aisle ${sayAisle(task.aisle)}, bay ${task.bay}, level ${task.level}`

export const sayPick = (task) => `Pick ${task.qty_requested} ${task.unit}`

// "Pick 5 box. Only 5 of 8 in the slot." when the slot couldn't cover the line.
function sayPickWithNote(state) {
  const ordered = state.orderedBySku[state.task.sku]
  return ordered && ordered > state.task.qty_requested
    ? `${sayPick(state.task)}. Only ${state.task.qty_requested} of ${ordered} in the slot.`
    : sayPick(state.task)
}

const sayShortQuestion = (state, qty) => `You said ${qty} of ${state.task.qty_requested}. Is that a short?`

/**
 * What Nova is asking right now, worded exactly as the reducer words it.
 * Used by voice to (re)speak the current prompt; null when nothing is asked.
 */
export function promptFor(state) {
  switch (state.step) {
    case 'waiting_for_check_digit':
      return sayLocation(state.task)
    case 'waiting_for_quantity':
      return sayPickWithNote(state)
    case 'confirming_short':
      return sayShortQuestion(state, state.pendingQty)
    default:
      return null
  }
}

// ---- State --------------------------------------------------------------------

export const initialState = {
  step: 'choosing_order',
  order: null, // {id, order_number}
  task: null, // the current next-task "task" object from the API
  picksLeft: 0,
  orderedBySku: {}, // sku -> qty on the order line, to spot reduced picks
  checkDigit: null, // the digit the picker read back, needed again to confirm
  pendingQty: null, // quantity waiting for "is that a short?" answer
  busy: false, // an API call is in flight: ignore input (no double taps)
  transcript: [], // [{id, who: 'nova' | 'picker', text, tone}]
}

let nextLineId = 1
const line = (who, text, tone = 'normal', note = null) => ({ id: nextLineId++, who, text, tone, note })
const nova = (state, text, tone) => [...state.transcript, line('nova', text, tone)]

export function pickReducer(state, action) {
  switch (action.type) {
    case 'busy':
      return { ...state, busy: action.busy }

    case 'picker_said':
      // note: optional small text, e.g. which speech alternative was used
      return { ...state, transcript: [...state.transcript, line('picker', action.text, 'normal', action.note)] }

    case 'nova_said':
      return { ...state, transcript: nova(state, action.text, action.tone) }

    case 'order_opened':
      return {
        ...initialState,
        step: 'choosing_order', // stays here until the first task loads
        order: action.order,
        orderedBySku: action.orderedBySku,
        transcript: [
          ...state.transcript,
          line('nova', `Order ${action.order.order_number}.`),
          ...action.notes.map((text) => line('nova', text, 'warn')),
        ],
      }

    case 'task_loaded':
      return {
        ...state,
        step: 'waiting_for_check_digit',
        task: action.task,
        picksLeft: action.picksLeft,
        checkDigit: null,
        pendingQty: null,
        transcript: nova(state, sayLocation(action.task)),
      }

    case 'check_ok':
      return {
        ...state,
        step: 'waiting_for_quantity',
        checkDigit: action.checkDigit,
        transcript: nova(state, sayPickWithNote(state)),
      }

    case 'check_wrong': // stay on the same step
      return { ...state, transcript: nova(state, 'Check the label and try again', 'error') }

    case 'ask_short':
      return {
        ...state,
        step: 'confirming_short',
        pendingQty: action.qty,
        transcript: nova(state, sayShortQuestion(state, action.qty), 'warn'),
      }

    case 'short_declined':
      return {
        ...state,
        step: 'waiting_for_quantity',
        pendingQty: null,
        transcript: nova(state, `OK. ${sayPick(state.task)}`),
      }

    case 'pick_confirmed': {
      const r = action.result
      if (r.status !== 'short') return { ...state, pendingQty: null }
      const text = r.drop_requested
        ? 'Short recorded, drop requested'
        : 'Short recorded, nothing in reserve to drop'
      return { ...state, pendingQty: null, transcript: nova(state, text, 'warn') }
    }

    case 'order_complete':
      return {
        ...state,
        step: 'order_complete',
        task: null,
        picksLeft: 0,
        transcript: nova(state, `Order ${state.order.order_number} complete.`, 'ok'),
      }

    case 'back_to_orders':
      return { ...initialState }

    default:
      throw new Error(`Unknown action: ${action.type}`)
  }
}
