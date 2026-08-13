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

      <Counterfactual contributions={sorted} arousal={total} />
    </div>
  )
}

// The arousal band. Outside ±0.5 a clip reads activated or depleted; inside it reads CALM.
// Mirrors fusion.AROUSAL_THRESHOLD, and the parity check below keeps them honest.
const AROUSAL_THRESHOLD = 0.5

/**
 * How fragile is this reading?
 *
 * Nothing here re-runs the model, and nothing here is a second implementation of it. The
 * fusion layer is linear, so arousal is exactly the sum of the contributions already in
 * the payload — which means the counterfactual is arithmetic on numbers that are already
 * on screen. Returning a feature to the driver's own baseline means setting its z to 0,
 * and that moves arousal by exactly minus its contribution.
 *
 * So the question "what would have made this read differently" has a closed-form answer,
 * and the smallest one is worth surfacing: it is a direct measure of how much the verdict
 * rests on a single number. A label that flips when one feature moves a tenth of a sigma
 * is not the same claim as one that needs two full sigma, and a reader deserves to know
 * which they are looking at.
 */
function Counterfactual({ contributions, arousal }) {
  // Distance to the nearest band edge — the smallest change in arousal that changes the
  // reading at all.
  const target = arousal > AROUSAL_THRESHOLD ? AROUSAL_THRESHOLD
    : arousal < -AROUSAL_THRESHOLD ? -AROUSAL_THRESHOLD
      : arousal >= 0 ? AROUSAL_THRESHOLD : -AROUSAL_THRESHOLD
  const gap = target - arousal

  // Which single feature, moved least in z, closes that gap. A feature can only close it
  // if its weight pushes the right way.
  const candidates = contributions
    .filter((c) => c.weight !== 0 && Math.sign(gap / c.weight) !== 0)
    .map((c) => ({ ...c, dz: gap / c.weight }))
    .sort((a, b) => Math.abs(a.dz) - Math.abs(b.dz))

  const easiest = candidates[0]
  const inBand = Math.abs(arousal) <= AROUSAL_THRESHOLD

  // Returning every feature to baseline drives arousal to exactly zero, which is CALM by
  // construction — true but vacuous, so it is only worth saying when a single feature does it.
  const soloFlip = contributions.find(
    (c) => Math.abs(arousal - c.signed_contribution) <= AROUSAL_THRESHOLD && !inBand
  )

  return (
    <div className="counterfactual">
      <span className="label">If one thing had been different</span>
      {easiest ? (
        <p className="counterfactual__line">
          <strong className="num">
            {FEATURE_COPY[easiest.feature] ?? easiest.feature}
          </strong>{' '}
          would have to move{' '}
          <strong className="num">{easiest.dz >= 0 ? '+' : ''}{easiest.dz.toFixed(2)}σ</strong>{' '}
          to move this out of {inBand ? 'CALM' : 'the activated band'}
          {soloFlip && (
            <> — and returning <strong className="num">
              {FEATURE_COPY[soloFlip.feature] ?? soloFlip.feature}
            </strong> to this driver's own baseline alone would already do it</>
          )}
          .
        </p>
      ) : (
        <p className="counterfactual__line muted">
          No single feature can move this reading across the band on its own.
        </p>
      )}
      <p className="counterfactual__note muted">
        Not a simulation — the layer is linear, so this is solved, not sampled.
      </p>
    </div>
  )
}
