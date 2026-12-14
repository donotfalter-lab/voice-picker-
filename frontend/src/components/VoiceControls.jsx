// Mic on/off, what Nova is doing right now, and how fast she talks.
const PHASE_TEXT = {
  off: '',
  idle: 'Voice on',
  speaking: 'Speaking…',
  listening: 'Listening…',
}

export default function VoiceControls({ support, micOn, onToggle, phase, rate, onRate }) {
  if (!support.ok) {
    return <div className="voice-controls voice-unsupported">{support.reason}</div>
  }

  return (
    <div className="voice-controls">
      <button
        className={`mic-button ${micOn ? 'mic-on' : ''}`}
        onClick={onToggle}
        aria-pressed={micOn}
      >
        {micOn ? 'Mic on' : 'Mic off'}
      </button>
      <span className={`voice-phase phase-${phase}`} aria-live="polite">
        {PHASE_TEXT[phase]}
      </span>
      <label className="rate">
        Rate {rate.toFixed(1)}
        <input
          type="range"
          min="0.7"
          max="1.5"
          step="0.1"
          value={rate}
          onChange={(e) => onRate(Number(e.target.value))}
        />
      </label>
    </div>
  )
}
