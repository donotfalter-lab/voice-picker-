import { useEffect, useRef } from 'react'

// Everything Nova said and the picker answered, newest at the bottom.
export default function Transcript({ lines }) {
  const endRef = useRef(null)
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' })
  }, [lines.length])

  return (
    <section className="transcript" aria-live="polite">
      {lines.map((l) => (
        <div key={l.id} className={`say say-${l.who} tone-${l.tone}`}>
          <span className="who">{l.who === 'nova' ? 'Nova' : 'You'}</span>
          <span>
            {l.text}
            {l.note && <small className="note"> {l.note}</small>}
          </span>
        </div>
      ))}
      <div ref={endRef} />
    </section>
  )
}
