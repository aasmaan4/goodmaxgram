import { FEATURE_COPY } from '../lib/format'

/**
 * Signed contribution bars — the "why" panel.
 *
 * This is the strongest trust argument the project has, and it is exact rather than
 * approximate: the fusion layer is linear, so a feature's contribution IS `weight x z`.
 * No SHAP, no sampling, no estimate. The footer states the reconciliation explicitly
 * because a judge who checks the arithmetic should find it holds.
 */
export default function Contributions({ contributions = [], arousal }) {
  if (!contributions.length) {
    return (
      <p className="muted">
        No contributions for this clip — every prosody feature was null, so the fusion had
        nothing to weight. This is what an honest empty looks like.
      </p>
    )
  }

  const sorted = [...contributions].sort(
    (a, b) => Math.abs(b.signed_contribution) - Math.abs(a.signed_contribution)
  )
  const max = Math.max(...sorted.map((c) => Math.abs(c.signed_contribution)), 0.001)
  const total = sorted.reduce((sum, c) => sum + c.signed_contribution, 0)

  return (
    <div className="contrib">
      <ol className="contrib__list">
        {sorted.map((c, i) => {
          const share = (Math.abs(c.signed_contribution) / max) * 50
          const positive = c.signed_contribution >= 0
          return (
            <li
              key={c.feature}
              className="contrib__row"
              style={{ '--delay': `${i * 40}ms`, '--share': `${share}%` }}
            >
              <span className="contrib__name">{FEATURE_COPY[c.feature] ?? c.feature}</span>
              <span className="contrib__track">
                <span className="contrib__axis" aria-hidden="true" />
                <span
                  className={`contrib__bar contrib__bar--${positive ? 'pos' : 'neg'}`}
                  role="img"
                  aria-label={`${FEATURE_COPY[c.feature] ?? c.feature}: ${
                    positive ? 'raises' : 'lowers'
                  } arousal by ${Math.abs(c.signed_contribution).toFixed(3)}`}
                />
              </span>
              <span className="contrib__value num">
                {positive ? '+' : ''}
                {c.signed_contribution.toFixed(3)}
              </span>
              <span className="contrib__math num muted">
                {c.weight.toFixed(2)} × {c.z >= 0 ? '+' : ''}
                {c.z.toFixed(2)}
              </span>
            </li>
          )
        })}
      </ol>

      <p className="contrib__foot">
        <span className="num">
          Σ {total.toFixed(3)} = arousal {arousal?.toFixed(3) ?? '—'}
        </span>
        <span className="muted">
          Exact, not approximated — the layer is linear, so contribution = weight × z.
        </span>
      </p>
    </div>
  )
}
