import { useEffect, useRef, useState } from 'react'

const PROMPTS = {
  waiting_for_check_digit: 'Check digit',
  waiting_for_quantity: 'Quantity picked',
  confirming_short: 'yes or no',
}

// One text box for whatever Nova is waiting for. During the short question
// it also shows big Yes / No buttons.
export default function InputBar({ step, busy, onSubmit }) {
  const [text, setText] = useState('')
  const inputRef = useRef(null)

  // Put the cursor back in the box whenever Nova asks something new.
  useEffect(() => {
    if (!busy) inputRef.current?.focus()
  }, [step, busy])

  if (!PROMPTS[step]) return null

  function submit(value) {
    const answer = value.trim()
    if (!answer || busy) return
    setText('')
    onSubmit(answer)
  }

  return (
    <form
      className="input-bar"
      onSubmit={(e) => {
        e.preventDefault()
        submit(text)
      }}
    >
      <label className="input-label" htmlFor="answer">
        {PROMPTS[step]}
      </label>
      <div className="input-row">
        <input
          id="answer"
          ref={inputRef}
          value={text}
          onChange={(e) => setText(e.target.value)}
          inputMode={step === 'confirming_short' ? 'text' : 'numeric'}
          autoComplete="off"
          disabled={busy}
        />
        <button className="big-button" type="submit" disabled={busy}>
          Enter
        </button>
      </div>
      {step === 'confirming_short' && (
        <div className="input-row">
          <button type="button" className="big-button yes" disabled={busy} onClick={() => submit('yes')}>
            Yes, short
          </button>
          <button type="button" className="big-button no" disabled={busy} onClick={() => submit('no')}>
            No
          </button>
        </div>
      )}
    </form>
  )
}
