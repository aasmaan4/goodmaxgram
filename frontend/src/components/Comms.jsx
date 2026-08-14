import { useState } from 'react'

/**
 * The comms window, and a message box that cuts what you type to the budget.
 *
 * This is the one panel in the app that makes a recommendation, and it is deliberately
 * about the CHANNEL rather than the driver — how much radio traffic they can absorb right
 * now, not how well they are doing. `backend/advisor.py` carries the same boundary.
 *
 * Two things are always on screen with the call: the reason it was made, and the fact
 * that the engineer decides. A window with no stated reason is one an engineer learns to
 * ignore, and a tool that sounds like it is issuing orders is one they resent.
 */

const WINDOW_COPY = {
  OPEN: { tone: 'open', headline: 'Safe to talk', hint: 'a full briefing fits' },
  CAUTION: { tone: 'caution', headline: 'Keep it short', hint: 'one instruction, one number' },
  CLOSED: { tone: 'closed', headline: 'Hold non-critical', hint: 'safety traffic still goes' },
}

/**
 * The compression rules, mirrored from `backend/advisor.py` so the box responds as you
 * type rather than after a round trip. Deliberately the same three passes in the same
 * order — filler, then justification, then everything that is not an instruction or a
 * number. If the two ever disagree, the backend is the one that is right.
 */
const FILLER = [
  /\b(okay|ok|so|right|alright|now then|well)\b[,\s]*/gi,
  /\bjust (to let you know|so you know|wanted to say)\b[,\s]*/gi,
  /\bwe(?:'re| are) (?:looking at|thinking about|going to see|seeing)\b/gi,
  /\bif you (?:can|could|would)\b/gi,
  /\bi (?:think|mean|guess|reckon)\b/gi,
  /\bat this (?:point|stage|moment)\b/gi,
  /\bas (?:you know|we discussed|it stands)\b/gi,
  /\b(kind of|sort of|a little bit|a bit of a)\b/gi,
  /\bplease\b/gi,
]
const SUBORDINATE = /\b(because|since|which|so that|that's why|as it|while|when|although|though)\b/i
const IMPERATIVES = new Set([
  'box', 'push', 'hold', 'stay', 'watch', 'target', 'lift', 'save', 'attack', 'defend',
  'pit', 'confirm', 'copy', 'manage', 'charge', 'deploy', 'check', 'switch', 'go',
])

const words = (text) => text.split(/\s+/).filter(Boolean)

function compress(message, budget) {
  const original = words(message ?? '').join(' ')
  if (!original) return { compressed: '', dropped: [], fits: true }

  const dropped = []
  let text = original
  if (words(text).length > budget) {
    for (const pattern of FILLER) text = text.replace(pattern, '')
    text = words(text).join(' ').replace(/^[,;\s]+|[,;\s]+$/g, '')
    dropped.push('filler')
  }
  if (words(text).length > budget) {
    const cut = text.split(SUBORDINATE)[0].trim().replace(/^[,;\s]+|[,;\s]+$/g, '')
    if (cut) {
      text = cut
      dropped.push('justification')
    }
  }
  if (words(text).length > budget) {
    const all = words(text)
    const kept = all.filter(
      (w) => IMPERATIVES.has(w.toLowerCase().replace(/[.,!?]/g, '')) || /\d/.test(w)
    )
    text = kept.length >= 2 ? kept.slice(0, budget).join(' ') : all.slice(0, budget).join(' ')
    dropped.push('everything but the instruction')
  }
  return {
    compressed: text.replace(/^[,;\s]+|[,;\s]+$/g, ''),
    dropped,
    fits: words(original).length <= budget,
  }
}

export default function Comms({ clip }) {
  const advisory = clip?.advisory
  const [message, setMessage] = useState(
    'Okay so I think at this point we want you to box on lap 32, because the degradation ' +
      'is worse than we modelled and if you could just hold position until then that would help.'
  )
  if (!advisory) return null

  const copy = WINDOW_COPY[advisory.radio_window] ?? WINDOW_COPY.OPEN
  const budget = advisory.word_budget
  const { compressed, dropped, fits } = compress(message, budget)
  const degraded = advisory.overrides?.includes('degraded')
  const hazard = advisory.overrides?.includes('hazard')
  const underReporting = advisory.overrides?.includes('under_reporting')

  return (
    <div className={`comms comms--${copy.tone}`}>
      <div className="comms__verdict">
        <strong className="comms__window">{copy.headline}</strong>
        <span className="comms__budget num">
          {budget}<em className="muted"> words</em>
        </span>
      </div>
      <p className="comms__hint muted">{copy.hint}</p>

      {/* An override is the interesting case, so it is named rather than folded into the
          reason paragraph — especially the hazard path, where the engineer should be able
          to see exactly which word opened the radio. */}
      {hazard && (
        <p className="comms__override comms__override--hazard">
          Opened on a safety term: {advisory.hazard_terms.map((t) => `“${t}”`).join(', ')}.
          A literal match, never a classifier.
        </p>
      )}
      {/* The most useful disagreement the system can find, so it is stated as a
          disagreement rather than folded into the reason paragraph: the words say one
          thing, the voice says another, and the two came from different measurements. */}
      {underReporting && (
        <p className="comms__override comms__override--mismatch">
          Says {advisory.downplay_terms.map((t) => `“${t}”`).join(', ')} — voice quality
          disagrees. Drivers downplay load; the larynx does not.
        </p>
      )}
      {degraded && (
        <p className="comms__override">No restriction — this reading is not strong enough to hold a call back.</p>
      )}

      <p className="comms__reason">{advisory.window_reason}</p>

      <div className="comms__action">
        <strong>{advisory.action.headline}</strong>
        <span className="muted">{advisory.action.rationale}</span>
      </div>

      <div className="comms__compose">
        <label className="label" htmlFor="comms-message">
          What you were going to say
        </label>
        <textarea
          id="comms-message"
          className="comms__input"
          rows={3}
          value={message}
          onChange={(event) => setMessage(event.target.value)}
        />
        <div className="comms__out">
          <span className="label">
            Cut to {budget}
            {dropped.length > 0 && <em className="muted"> — dropped {dropped.join(', ')}</em>}
            {fits && <em className="muted"> — already fits</em>}
          </span>
          <p className="comms__compressed" aria-live="polite">{compressed || '—'}</p>
        </div>
      </div>

      <p className="comms__disclaimer muted">{advisory.disclaimer}</p>
    </div>
  )
}
