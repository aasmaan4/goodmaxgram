import { FLAG_COPY, quadrantOf, labelText, visibleFlags } from '../lib/format'

/**
 * The verdict, its confidence, and its flags — always together.
 *
 * docs/schema.md rule 4 ("never trust label alone") is a UI requirement, not a data note.
 * There is deliberately no code path in this component that renders a label without its
 * confidence ring and its flag row.
 */

function ConfidenceRing({ value }) {
  const size = 92
  const stroke = 7
  const radius = (size - stroke) / 2
  const circumference = 2 * Math.PI * radius
  const filled = circumference * (value ?? 0)

  return (
    <svg className="ring" width={size} height={size} role="img"
         aria-label={`Confidence ${Math.round((value ?? 0) * 100)} percent`}>
      <circle cx={size / 2} cy={size / 2} r={radius} fill="none"
              stroke="var(--line)" strokeWidth={stroke} />
      <circle
        cx={size / 2} cy={size / 2} r={radius} fill="none"
        stroke="currentColor" strokeWidth={stroke} strokeLinecap="butt"
        strokeDasharray={`${filled} ${circumference}`}
        transform={`rotate(-90 ${size / 2} ${size / 2})`}
        className="ring__fill"
      />
      <text x="50%" y="50%" className="ring__text num" textAnchor="middle" dominantBaseline="central">
        {value == null ? '—' : value.toFixed(2)}
      </text>
    </svg>
  )
}

import Witnesses from './Witnesses'

export default function StatePanel({ clip }) {
  const fusion = clip?.fusion
  if (!fusion) return null

  const quadrant = quadrantOf(fusion.label)
  const flags = visibleFlags(clip.flags, fusion)

  return (
    <div className="state" style={{ '--q': quadrant.color }}>
      <div className="state__main">
        <div className="state__verdict">
          <strong className="state__label">{labelText(fusion.label)}</strong>
          <span className="state__gloss muted">{quadrant.gloss}</span>
        </div>
        <div className="state__ring">
          <ConfidenceRing value={fusion.confidence} />
          <span className="label">Confidence</span>
        </div>
      </div>

      <dl className="state__axes">
        <div>
          <dt className="label">Arousal</dt>
          <dd className="num state__axis">
            {fusion.arousal >= 0 ? '+' : ''}
            {fusion.arousal?.toFixed(2) ?? '—'}
            {fusion.trend_arousal != null && (
              <span title={`Session Trend: ${fusion.trend_arousal.toFixed(2)}`} style={{marginLeft: '4px'}}>
                {fusion.trend_arousal > 0 ? '↗' : '↘'}
              </span>
            )}
            {/* The panel must not claim a personal baseline for a number that was scored
                against the field. Same axis, weaker claim, said out loud. */}
            <em className="muted">
              {fusion.baseline_source === 'population'
                ? ' z vs the field'
                : ' z vs own baseline'}
            </em>
            {/* The point estimate comes off a baseline of seven other clips. Printing it
                alone is the false precision PRODUCT.md calls a toy. */}
            {fusion.arousal_ci && (
              <em className="state__ci num">
                90% {fusion.arousal_ci.low >= 0 ? '+' : ''}{fusion.arousal_ci.low.toFixed(2)}
                {' … '}
                {fusion.arousal_ci.high >= 0 ? '+' : ''}{fusion.arousal_ci.high.toFixed(2)}
              </em>
            )}
          </dd>
        </div>
        <div>
          <dt className="label">Valence</dt>
          <dd className="num state__axis">
            {fusion.valence >= 0 ? '+' : ''}
            {fusion.valence?.toFixed(2) ?? '—'}
            {fusion.trend_valence != null && (
              <span title={`Session Trend: ${fusion.trend_valence.toFixed(2)}`} style={{marginLeft: '4px'}}>
                {fusion.trend_valence > 0 ? '↗' : '↘'}
              </span>
            )}
            <em className="muted"> near-absolute</em>
          </dd>
        </div>
        {/* The second axis. It sits beside the quadrant rather than inside it: strain is
            reported, not folded into the label. `effort_quality` is withheld at rest,
            because clean and strained both just mean resting there. */}
        {fusion.strain != null && (
          <div>
            <dt className="label">Strain</dt>
            <dd className="num state__axis">
              {fusion.strain >= 0 ? '+' : ''}
              {fusion.strain.toFixed(2)}
              <em className="muted"> voice quality</em>
              {/* The strain reading has two explanations when HNR is far from normal,
                  and the audio cannot separate them. Say so next to the number. */}
              {fusion.channel_mismatch && (
                <em className="state__effort state__effort--strained">
                  recorded unlike this driver's other clips — read with care
                </em>
              )}
              {fusion.effort_quality && (
                <em className={`state__effort state__effort--${fusion.effort_quality}`}>
                  {fusion.effort_quality === 'strained'
                    ? 'effort is costing something'
                    : 'effort looks clean'}
                </em>
              )}
            </dd>
          </div>
        )}
      </dl>

      {flags.length > 0 && (
        <ul className="flags" aria-label="Caveats on this reading">
          {flags.map((name) => (
            <li key={name} className={`flag flag--${name}`}>
              <span className="flag__name">{FLAG_COPY[name]?.short ?? name}</span>
              <span className="flag__why">{FLAG_COPY[name]?.why ?? ''}</span>
            </li>
          ))}
        </ul>
      )}
          <Witnesses clip={clip} />
    </div>
  )
}
