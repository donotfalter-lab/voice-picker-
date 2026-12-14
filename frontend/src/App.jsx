import { useCallback, useEffect, useState } from 'react'

import * as api from './api.js'
import CurrentPick from './components/CurrentPick.jsx'
import InputBar from './components/InputBar.jsx'
import OrderList from './components/OrderList.jsx'
import ShelfLabels from './components/ShelfLabels.jsx'
import Transcript from './components/Transcript.jsx'
import VoiceControls from './components/VoiceControls.jsx'
import { initialState, pickReducer } from './pickFlow.js'
import { useTrackedReducer } from './useTrackedReducer.js'
import { useVoiceSession } from './useVoiceSession.js'
import { isSupported } from './voice.js'
import './App.css'

const voiceSupport = isSupported()

export default function App() {
  const [state, dispatch, stateRef, whenSettled] = useTrackedReducer(pickReducer, initialState)
  const [orders, setOrders] = useState([])
  const [slots, setSlots] = useState([])
  const [micOn, setMicOn] = useState(false)

  const refreshOrders = useCallback(() => api.listOrders().then(setOrders), [])
  const refreshSlots = useCallback(() => api.listInventory().then(setSlots), [])

  useEffect(() => {
    // Loads data only. Voice is never started from an effect.
    refreshOrders().catch((e) => dispatch({ type: 'nova_said', text: e.message, tone: 'error' }))
    refreshSlots().catch(() => {})
  }, [refreshOrders, refreshSlots, dispatch])

  // Run one API step: block input while it's in flight, and turn any API
  // error into a Nova line without leaving the current step.
  async function run(work) {
    dispatch({ type: 'busy', busy: true })
    try {
      await work()
    } catch (e) {
      dispatch({ type: 'nova_said', text: e.message, tone: 'error' })
    } finally {
      dispatch({ type: 'busy', busy: false })
    }
  }

  async function loadNextTask(orderId) {
    const next = await api.getNextTask(orderId)
    if (next.task) dispatch({ type: 'task_loaded', task: next.task, picksLeft: next.picks_left })
    else dispatch({ type: 'order_complete' })
  }

  // Start: create the tasks, and mention any line the pick slot can't cover.
  const startOrder = (order) =>
    run(async () => {
      const started = await api.startOrder(order.id)
      const orderedBySku = Object.fromEntries(started.lines.map((l) => [l.sku, l.qty_ordered]))
      const notes = started.lines
        .filter((l) => l.short_by > 0)
        .map((l) =>
          l.pick_task_id === null
            ? `SKU ${l.sku}: none available, short ${l.short_by}.`
            : `SKU ${l.sku}: only ${l.qty_allocated} of ${l.qty_ordered} in the slot` +
              (l.drop_requested ? ', drop requested.' : '.'),
        )
      dispatch({ type: 'order_opened', order, orderedBySku, notes })
      await loadNextTask(order.id)
    })

  // Resume: tasks already exist, so skip /start.
  const resumeOrder = (order) =>
    run(async () => {
      const detail = await api.getOrder(order.id)
      const orderedBySku = Object.fromEntries(detail.lines.map((l) => [l.sku, l.quantity]))
      dispatch({ type: 'order_opened', order, orderedBySku, notes: [] })
      await loadNextTask(order.id)
    })

  const confirm = (qty) =>
    run(async () => {
      const result = await api.confirmPick(state.task.task_id, state.checkDigit, qty)
      dispatch({ type: 'pick_confirmed', result })
      await refreshSlots() // watch inventory drop on the shelf labels
      if (result.order_complete) dispatch({ type: 'order_complete' })
      else await loadNextTask(state.order.id)
    })

  // The picker answered (typed, or voice turned into the same text).
  // What it means depends on the step. Returns a promise for any API work,
  // so the voice loop can wait for it.
  //   heard: what speech recognition heard (shown instead of the answer)
  //   note:  small text, e.g. which speech alternative was used
  function handleAnswer(answer, heard, note) {
    dispatch({ type: 'picker_said', text: heard ?? answer, note })

    if (state.step === 'waiting_for_check_digit') {
      if (!/^\d+$/.test(answer)) {
        dispatch({ type: 'nova_said', text: 'Say the check digit on the label', tone: 'error' })
        return Promise.resolve()
      }
      const digit = Number(answer)
      return run(async () => {
        const { ok } = await api.verifyLocation(state.task.task_id, digit)
        dispatch(ok ? { type: 'check_ok', checkDigit: digit } : { type: 'check_wrong' })
      })
    }

    if (state.step === 'waiting_for_quantity') {
      if (!/^\d+$/.test(answer)) {
        dispatch({ type: 'nova_said', text: 'Say the quantity as a number', tone: 'error' })
        return Promise.resolve()
      }
      const qty = Number(answer)
      // Too many goes to the API on purpose: it answers with a clear 400.
      if (qty < state.task.qty_requested) {
        dispatch({ type: 'ask_short', qty })
        return Promise.resolve()
      }
      return confirm(qty)
    }

    if (state.step === 'confirming_short') {
      const yes = /^(y|yes|short)$/i.test(answer)
      const no = /^(n|no)$/i.test(answer)
      if (yes) return confirm(state.pendingQty)
      if (no) dispatch({ type: 'short_declined' })
      else dispatch({ type: 'nova_said', text: 'Say yes or no', tone: 'error' })
    }
    return Promise.resolve()
  }

  const voice = useVoiceSession({
    stateRef,
    whenSettled,
    dispatch,
    handleAnswer,
    onStopped: () => setMicOn(false), // "stop", or the mic was blocked
  })

  // One path for typed input: while a voice session runs, typing goes to it
  // (Nova stops talking, the typed answer wins). Otherwise, as before.
  function handleTyped(text) {
    if (!voice.submitTyped(text)) handleAnswer(text)
  }

  // Voice starts only from these clicks, never from an effect.
  function onStart(order) {
    const done = startOrder(order)
    if (micOn) voice.start({ after: done })
  }
  function onResume(order) {
    const done = resumeOrder(order)
    if (micOn) voice.start({ after: done })
  }
  function toggleMic() {
    if (micOn) {
      voice.stop()
      setMicOn(false)
      return
    }
    setMicOn(true)
    const midOrder = ['waiting_for_check_digit', 'waiting_for_quantity', 'confirming_short'].includes(state.step)
    if (midOrder) voice.start({ sayPromptNow: true })
  }

  function backToOrders() {
    voice.stop()
    dispatch({ type: 'back_to_orders' })
    refreshOrders().catch((e) => dispatch({ type: 'nova_said', text: e.message, tone: 'error' }))
  }

  const picking = state.step !== 'choosing_order' || state.order !== null

  return (
    <div className="app">
      <header className="top-bar">
        <h1>Nova</h1>
        {state.order && <span className="top-order">{state.order.order_number}</span>}
        <VoiceControls
          support={voiceSupport}
          micOn={micOn}
          onToggle={toggleMic}
          phase={voice.active ? voice.phase : 'off'}
          rate={voice.rate}
          onRate={voice.setRate}
        />
        {picking && (
          <button className="small-button" onClick={backToOrders} disabled={state.busy}>
            Orders
          </button>
        )}
      </header>

      <main className="layout">
        <div className="main-column">
          {!picking && (
            <OrderList orders={orders} onStart={onStart} onResume={onResume} busy={state.busy} />
          )}

          <CurrentPick
            task={state.task}
            picksLeft={state.picksLeft}
            orderedQty={state.task ? state.orderedBySku[state.task.sku] : undefined}
          />

          {state.step === 'order_complete' && (
            <section className="complete">
              <div className="complete-text">Order complete</div>
              <button className="big-button" onClick={backToOrders}>
                Back to orders
              </button>
            </section>
          )}

          <InputBar step={state.step} busy={state.busy} onSubmit={handleTyped} />
          <Transcript lines={state.transcript} />
        </div>

        <ShelfLabels slots={slots} currentCode={state.task?.code} />
      </main>
    </div>
  )
}
