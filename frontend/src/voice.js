// Browser speech: Nova talks (speechSynthesis) and listens (SpeechRecognition).
// Only Chrome and Edge have speech recognition; check isSupported() first.

const Recognition = typeof window !== 'undefined'
  ? window.SpeechRecognition || window.webkitSpeechRecognition
  : undefined

export function isSupported() {
  if (!Recognition || typeof window.speechSynthesis === 'undefined') {
    return { ok: false, reason: 'Voice needs Chrome or Edge (this browser has no speech recognition). Typing still works.' }
  }
  return { ok: true, reason: '' }
}

// ---- Rate (how fast Nova talks), remembered between visits -----------------

export const getRate = () => Number(localStorage.getItem('nova.rate')) || 1.0
export const setRate = (rate) => localStorage.setItem('nova.rate', String(rate))

// ---- Speaking -----------------------------------------------------------------

let chosenVoice = null

// Chrome loads its voice list a moment after the page opens.
function loadVoices() {
  const voices = speechSynthesis.getVoices()
  if (voices.length) return Promise.resolve(voices)
  return new Promise((resolve) => {
    const done = () => resolve(speechSynthesis.getVoices())
    speechSynthesis.addEventListener('voiceschanged', done, { once: true })
    setTimeout(done, 1000) // some browsers never fire it
  })
}

async function pickVoice() {
  if (chosenVoice) return chosenVoice
  const voices = await loadVoices()
  const enUS = voices.filter((v) => /^en[-_]US$/i.test(v.lang))
  chosenVoice =
    enUS.find((v) => /Google|Natural|Aria|Jenny/i.test(v.name)) ||
    enUS[0] ||
    voices.find((v) => /^en/i.test(v.lang)) ||
    null
  return chosenVoice
}

/** Say text out loud. Resolves when Nova has finished (or was cut off). */
export async function speak(text, { rate = getRate() } = {}) {
  const voice = await pickVoice()
  speechSynthesis.cancel() // never talk over ourselves

  return new Promise((resolve) => {
    const utterance = new SpeechSynthesisUtterance(text)
    if (voice) utterance.voice = voice
    utterance.lang = voice?.lang ?? 'en-US'
    utterance.rate = rate

    let finished = false
    const finish = () => {
      if (finished) return
      finished = true
      clearTimeout(safety)
      resolve()
    }
    // Chrome sometimes never fires onend. Stop the speech before resolving,
    // or listening could start while Nova is still talking and she'd hear herself.
    const safety = setTimeout(() => {
      speechSynthesis.cancel()
      finish()
    }, (text.length * 90) / rate + 2000)

    utterance.onend = finish
    utterance.onerror = finish // includes being cancelled by stopSpeaking()
    speechSynthesis.speak(utterance)
  })
}

export function stopSpeaking() {
  if (typeof window !== 'undefined' && window.speechSynthesis) speechSynthesis.cancel()
}

// ---- Listening ----------------------------------------------------------------

/**
 * Listen for one answer. Resolves with every alternative Chrome heard
 * (best guess first, up to 3). Rejects with Error('no-speech'), 'aborted',
 * 'not-allowed', 'network', ... The signal aborts listening (typed input).
 */
export function listenOnce({ signal } = {}) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(new Error('aborted'))

    const rec = new Recognition()
    rec.lang = 'en-US'
    rec.interimResults = false
    rec.maxAlternatives = 3
    rec.continuous = false

    let settled = false
    const settle = (fn, value) => {
      if (settled) return
      settled = true
      signal?.removeEventListener('abort', onAbort)
      fn(value)
    }
    const onAbort = () => {
      rec.abort()
      settle(reject, new Error('aborted'))
    }
    signal?.addEventListener('abort', onAbort)

    rec.onresult = (event) => {
      const result = event.results[0]
      const alternatives = Array.from(result, (alt) => alt.transcript.trim()).filter(Boolean)
      if (alternatives.length) settle(resolve, alternatives)
      else settle(reject, new Error('no-speech'))
    }
    rec.onerror = (event) => settle(reject, new Error(event.error || 'error'))
    rec.onend = () => settle(reject, new Error('no-speech')) // ended without a result

    try {
      rec.start()
    } catch (e) {
      settle(reject, new Error(e?.name === 'InvalidStateError' ? 'busy' : 'error'))
    }
  })
}
