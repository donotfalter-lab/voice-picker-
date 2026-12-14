import { useCallback, useLayoutEffect, useRef, useState } from 'react'

import { toCommand, toDigits, toQuantity, toYesNo } from './parse.js'
import { promptFor } from './pickFlow.js'
import { getRate, listenOnce, setRate as saveRate, speak, stopSpeaking } from './voice.js'

// Voice is a second way into the SAME handleAnswer the typed flow uses.
// It never decides anything itself: it turns speech into the same answer
// strings you'd type, and the API still checks everything.

const PROMPT_STEPS = new Set(['waiting_for_check_digit', 'waiting_for_quantity', 'confirming_short'])

// Same wording as the typed flow's error lines in App.jsx.
const REPROMPT = {
  waiting_for_check_digit: 'Say the check digit on the label',
  waiting_for_quantity: 'Say the quantity as a number',
  confirming_short: 'Say yes or no',
}

// For each step: heard text -> {answer} | {say} | null (didn't understand).
const HANDLERS = {
  waiting_for_check_digit(text) {
    const digits = toDigits(text)
    if (digits) return { answer: digits }
    if (toCommand(text) === 'short') return { say: 'Read the check digit first.' }
    return null
  },
  waiting_for_quantity(text) {
    const qty = toQuantity(text)
    if (qty !== null) return { answer: String(qty) }
    if (toCommand(text) === 'short') return { say: 'How many did you pick?' }
    return null
  },
  confirming_short(text) {
    const yesNo = toYesNo(text)
    return yesNo ? { answer: yesNo } : null
  },
}

const ERROR_WORDS = {
  'not-allowed': 'Microphone is blocked. Allow it in the browser and turn the mic back on.',
  'service-not-allowed': 'Microphone is blocked. Allow it in the browser and turn the mic back on.',
  'audio-capture': 'No microphone found.',
  network: 'Speech service is unreachable. Voice off; typing still works.',
}

export function useVoiceSession({ stateRef, whenSettled, dispatch, handleAnswer, onStopped }) {
  const [active, setActive] = useState(false)
  const [phase, setPhase] = useState('idle') // 'idle' | 'speaking' | 'listening'
  const [rate, setRateState] = useState(getRate)
  const session = useRef(null)
  const rateRef = useRef(rate)
  const handleAnswerRef = useRef(handleAnswer)
  const onStoppedRef = useRef(onStopped)

  // Always call the latest versions (they close over the latest state).
  useLayoutEffect(() => {
    handleAnswerRef.current = handleAnswer
    onStoppedRef.current = onStopped
  })

  const setRate = useCallback((value) => {
    rateRef.current = value
    saveRate(value)
    setRateState(value)
  }, [])

  // ---- helpers bound to one session ----------------------------------------

  // Speak every Nova line added since we last spoke: exactly what the
  // Transcript shows. If the picker typed something meanwhile, stop talking.
  async function speakNewLines(s) {
    const lines = stateRef.current.transcript.filter((l) => l.id > s.lastSpokenId)
    for (const l of lines) {
      if (s.stopped || s.typedQueue.length) break
      if (l.who === 'nova') {
        setPhase('speaking')
        await speak(l.text, { rate: rateRef.current })
      }
      s.lastSpokenId = l.id
    }
    const newest = stateRef.current.transcript.at(-1)?.id ?? 0
    if (s.typedQueue.length || s.stopped) s.lastSpokenId = Math.max(s.lastSpokenId, newest)
    setPhase('idle')
  }

  // Add a Nova line to the Transcript, then speak it.
  async function say(s, text, tone) {
    dispatch({ type: 'nova_said', text, tone })
    await whenSettled()
    await speakNewLines(s)
  }

  // Wait for the picker: voice or typed, whichever comes first.
  function waitForInput(s) {
    if (s.typedQueue.length) return Promise.resolve({ alternatives: [s.typedQueue.shift()], typed: true })
    const abort = new AbortController()
    s.abortListen = abort
    return new Promise((resolve, reject) => {
      s.typedWaiter = (text) => {
        abort.abort()
        resolve({ alternatives: [text], typed: true })
      }
      setPhase('listening')
      listenOnce({ signal: abort.signal }).then(
        (alternatives) => resolve({ alternatives, typed: false }),
        reject, // ignored if typed input already resolved
      )
    }).finally(() => {
      s.typedWaiter = null
      s.abortListen = null
      setPhase('idle')
    })
  }

  /**
   * ask(prompt, handle): speak the prompt (any new Transcript lines), then
   * wait for an answer and retry until handle() understands one.
   * Returns {answer, heard, note}, or null if the session ended.
   */
  async function ask(s, prompt, handle, step) {
    await speakNewLines(s)
    let networkErrors = 0

    while (!s.stopped) {
      let input
      try {
        input = await waitForInput(s)
      } catch (e) {
        if (s.stopped) return null
        const code = e.message
        if (code === 'no-speech' || code === 'aborted' || code === 'busy') continue // silence: listen again
        if (code === 'network' && networkErrors++ < 1) continue // the speech service blips: retry once
        await say(s, ERROR_WORDS[code] ?? `Voice stopped (${code}). Typing still works.`, 'error')
        end(s, { micOff: true })
        return null
      }
      networkErrors = 0

      const alts = input.alternatives
      let reply = null
      for (let i = 0; i < alts.length; i++) {
        const command = toCommand(alts[i])
        if (command === 'stop') {
          dispatch({ type: 'picker_said', text: alts[i] })
          await say(s, 'Voice off. Typing still works.')
          end(s, { micOff: true })
          return null
        }
        if (command === 'repeat') {
          dispatch({ type: 'picker_said', text: alts[i] })
          reply = { say: prompt, repeat: true }
          break
        }
        const result = handle(alts[i])
        if (result?.answer !== undefined) {
          const note =
            i > 0 ? `(alt ${i + 1} of ${alts.length}; first guess: '${alts[0]}')` : null
          return { answer: result.answer, heard: alts[i], note }
        }
        reply ??= result // first {say} wins
      }

      if (!reply?.repeat) {
        const also = alts.length > 1 ? `(also heard: ${alts.slice(1).map((a) => `'${a}'`).join(', ')})` : null
        dispatch({ type: 'picker_said', text: alts[0], note: also })
      }
      await say(s, reply?.say ?? REPROMPT[step], reply?.repeat ? undefined : 'error')
    }
    return null
  }

  function end(s, { micOff = false } = {}) {
    if (s.stopped) return
    s.stopped = true
    s.abortListen?.abort()
    stopSpeaking()
    if (session.current === s) {
      session.current = null
      setActive(false)
      setPhase('idle')
    }
    if (micOff) onStoppedRef.current?.()
  }

  async function loop(s, { after, sayPromptNow }) {
    try {
      if (after) await after
      await whenSettled()
      if (sayPromptNow) {
        const prompt = promptFor(stateRef.current)
        if (prompt) dispatch({ type: 'nova_said', text: prompt })
      }
      while (!s.stopped) {
        await whenSettled()
        const state = stateRef.current
        if (!PROMPT_STEPS.has(state.step)) {
          await speakNewLines(s) // e.g. "Order ORD-1001 complete."
          break
        }
        const reply = await ask(s, promptFor(state), HANDLERS[state.step], state.step)
        if (!reply || s.stopped) break
        await handleAnswerRef.current(reply.answer, reply.heard, reply.note)
      }
    } finally {
      end(s)
    }
  }

  // ---- public API -----------------------------------------------------------

  /**
   * Start a voice session. Call ONLY from a click handler (Start, Resume,
   * mic toggle), never from useEffect: StrictMode runs effects twice.
   *   after:         a promise to wait for first (the Start/Resume API calls)
   *   sayPromptNow:  mic switched on mid-order: say only the current prompt
   */
  const start = ({ after, sayPromptNow = false } = {}) => {
    if (session.current) end(session.current)
    const s = {
      stopped: false,
      typedQueue: [],
      typedWaiter: null,
      abortListen: null,
      // Never read out old lines: only what's added from now on.
      lastSpokenId: stateRef.current.transcript.at(-1)?.id ?? 0,
    }
    session.current = s
    setActive(true)
    loop(s, { after, sayPromptNow })
  }

  const stop = () => {
    if (session.current) end(session.current)
  }

  /** Typed input while a session runs: Nova stops talking, typed text wins. */
  const submitTyped = (text) => {
    const s = session.current
    if (!s) return false
    stopSpeaking()
    if (s.typedWaiter) s.typedWaiter(text)
    else s.typedQueue.push(text)
    return true
  }

  return { active, phase, rate, setRate, start, stop, submitTyped }
}
