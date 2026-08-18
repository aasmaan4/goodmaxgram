import { isReadable, quadrantOf, labelText } from '../lib/format'

/**
 * The per-driver baseline, demonstrated rather than asserted.
 *
 * "We normalise against each driver's own baseline" is differentiator #2 and it has been
 * a claim in the README since the first commit. This finds the strongest counter-example
 * to the objection it answers — *"isn't he just a loud guy?"* — in the corpus itself:
 * two clips from DIFFERENT drivers whose raw pitch is nearly identical and whose labels
 * are not, because each is measured against its own driver's normal.
 *
 * Nothing is staged. The pair is selected at render time by scanning every scored clip,
 * so it follows the corpus: add a weekend and the strongest pair may change. If no such
 * pair exists the panel says so instead of showing a weak one, because a demonstration
 * that has to be squinted at is worse than none.
 */

// How close two raw pitches must be before the comparison is worth making. 5 Hz is well
// inside the spread of a single speaker, so a reader cannot attribute the different
// labels to the pitch difference.
const MAX_HZ_GAP = 5

export function findPair(clips) {
  const usable = clips
    .filter((c) => c.prosody?.f0_mean?.raw != null && c.prosody?.f0_mean?.z != null)
    .filter((c) => isReadable(c.fusion.label))
    // C33: never demonstrate the baseline on a clip whose segment may not be the driver.
    // The whole argument is "this is the same person's normal", so a contaminated segment
    // would be showcasing the pipeline's worst open bug as if it were its best feature.
    .filter((c) => !c.flags?.speaker_suspect)

  let best = null
  for (let i = 0; i < usable.length; i++) {
    for (let j = i + 1; j < usable.length; j++) {
      const a = usable[i]
      const b = usable[j]
      if (a.identity.driver_id === b.identity.driver_id) continue
      if (a.fusion.label === b.fusion.label) continue
      const gap = Math.abs(a.prosody.f0_mean.raw - b.prosody.f0_mean.raw)
      if (gap > MAX_HZ_GAP) continue
      // Prefer the tightest raw match; that is what makes the point hardest to argue with.
      if (!best || gap < best.gap) best = { gap, a, b }
    }
  }
  return best
}

export default function SameVoice({ clips = [] }) {
  const pair = findPair(clips)

  if (!pair) {
    return (
      <p className="muted samevoice__empty">
        No two clips from different drivers in this corpus share a raw pitch closely enough
        to make the comparison. Rather than show a weak pair, the panel says so.
      </p>
    )
  }

  const { a, b, gap } = pair

  return (
    <div className="samevoice">
      <div className="samevoice__pair">
        {[a, b].map((clip) => {
          const quadrant = quadrantOf(clip.fusion.label)
          return (
            <div className="samevoice__side" key={clip.identity.clip_id}>
              <span className="samevoice__driver num">
                {clip.identity.driver_acronym} · {clip.identity.grand_prix.replace(' Grand Prix', '')}
              </span>

              <dl className="samevoice__rows">
                <div>
                  <dt className="label">Raw pitch</dt>
                  <dd className="num samevoice__raw">{clip.prosody.f0_mean.raw.toFixed(1)} Hz</dd>
                </div>
                <div>
                  <dt className="label">vs own baseline</dt>
                  <dd className="num samevoice__z">
                    {clip.prosody.f0_mean.z >= 0 ? '+' : ''}
                    {clip.prosody.f0_mean.z.toFixed(2)}σ
                  </dd>
                </div>
              </dl>

              <span className="samevoice__label" style={{ color: quadrant.color }}>
                {labelText(clip.fusion.label)}
              </span>
            </div>
          )
        })}
      </div>

      <p className="samevoice__note muted">
        Two drivers, <strong className="num">{gap.toFixed(1)} Hz</strong> apart on raw pitch —
        closer than either speaker's own spread — and different readings. A global threshold
        would have to give these the same answer. Each is scored against its own driver's
        normal instead, which is the whole of differentiator #2 and the reason
        “isn't he just a loud guy?” has an answer.
      </p>
    </div>
  )
}
