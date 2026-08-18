import { useEffect, useRef, useState } from 'react'
import StatePanel from './StatePanel'
import Contributions from './Contributions'

/**
 * Adversarial Mode — hand the skeptic the controls.
 *
 * Four sliders that damage the audio, and a reading that degrades as they move. Everything
 * on screen is a lookup into `perturb__<clip_id>.json`, precomputed by
 * scripts/20_perturbation_grid.py: PRODUCT.md principle 6 says the demo must not be able to
 * fail, and a wav2vec2 forward pass on conference wifi is exactly the kind of thing that
 * fails. There is no inference here, only a dictionary index.
 *
 * ONE SLIDER AT A TIME, and this is a data honesty constraint rather than a UI preference.
 * The grid holds each perturbation swept alone — 4 x 5 = 20 scored points per clip. Every
 * combination would be 5^4 = 625, which is not what was computed, so moving a slider
 * returns the others to zero rather than showing a reading for a combination nobody
 * measured. The note under the sliders says so on screen.
 *
 * The audio is the SPLICED DRIVER AUDIO the scorer measured, not the original clip with an
 * effect painted over it — so what a judge hears is the model's actual input.
 */

const REST = { noise: 0, clipping: 0, bitrate: 0, truncation: 0 }

const pct = (v) => (v == null ? '—' : `${Math.round(v * 100)}%`)

export default function Adversarial({ clipId, clip }) {
  const [grid, setGrid] = useState(null)
  const [missing, setMissing] = useState(false)
  const [steps, setSteps] = useState(REST)
  const [active, setActive] = useState(null)
  const audioRef = useRef(null)

  useEffect(() => {
    if (!clipId) return undefined
    let cancelled = false
    setGrid(null)
    setMissing(false)
    setSteps(REST)
    setActive(null)

    fetch(`/fixtures/perturb__${encodeURIComponent(clipId)}.json`)
      .then((r) => {
        if (!r.ok) throw new Error('no grid')
        return r.json()
      })
      .then((payload) => !cancelled && setGrid(payload))
      .catch(() => !cancelled && setMissing(true))

    return () => {
      cancelled = true
    }
  }, [clipId])

  if (missing) {
    return (
      <p className="muted">
        No perturbation grid for this clip. The grid is precomputed for the Story Mode beats
        only — scoring twenty variants per clip takes a loaded SER model, so it is built
        offline by <code>python scripts/20_perturbation_grid.py</code> rather than on demand.
        Pick a Story Mode moment to attack this one.
      </p>
    )
  }
  if (!grid) return <p className="muted">Loading the grid…</p>

  // At rest every slider is 0 and every slider's level-0 point IS the baseline, so the
  // panel opens showing the clip's real reading rather than a special case.
  const point = active ? grid.grid[active][steps[active]] : grid.baseline
  const damaged = Boolean(active && steps[active] > 0)

  const move = (name, step) => {
    // Zeroing the others is the honesty constraint, not tidiness — see the header.
    setSteps({ ...REST, [name]: step })
    setActive(step > 0 ? name : null)
  }

  const play = () => {
    const el = audioRef.current
    if (!el) return
    el.currentTime = 0
    el.play().catch(() => {})
  }

  return (
    <div className="adv">
      <ul className="adv__sliders">
        {grid.sliders.map((slider) => {
          const step = steps[slider.name]
          return (
            <li key={slider.name} className="adv__slider">
              <label className="adv__label" htmlFor={`adv-${slider.name}`}>
                <span>{slider.label}</span>
                <span className="adv__stop num">{slider.stops[step]}</span>
              </label>
              <input
                id={`adv-${slider.name}`}
                type="range"
                min="0"
                max={grid.levels.length - 1}
                step="1"
                value={step}
                onChange={(e) => move(slider.name, Number(e.target.value))}
                aria-describedby={`adv-why-${slider.name}`}
              />
              <span id={`adv-why-${slider.name}`} className="adv__why muted">
                {slider.why}
              </span>
            </li>
          )
        })}
      </ul>

      <p className="adv__protocol muted">
        One at a time. Each perturbation was swept alone — {grid.sliders.length} ×{' '}
        {grid.levels.length} = {grid.sliders.length * grid.levels.length} scored points for
        this clip. Every combination would be {grid.levels.length}
        <sup>{grid.sliders.length}</sup> = {grid.levels.length ** grid.sliders.length}, which
        was not computed, so moving one slider returns the others to rest.
      </p>

      <div className="adv__reading">
        <StatePanel clip={{ fusion: point, flags: grid.flags }} />
        <Contributions contributions={point.contributions} arousal={point.arousal} />
      </div>

      <div className="adv__audio">
        <button
          type="button"
          className="adv__play"
          onClick={play}
          disabled={!point.audio}
          title={point.audio ? 'Hear what the model was given' : 'Move a slider to hear the damage'}
        >
          ▶ Hear it
        </button>
        <span className="muted">
          {point.audio
            ? 'The spliced driver audio the scorer measured — the model’s input, not a preview.'
            : 'At rest this is the untouched clip; the Radio panel already plays it.'}
        </span>
        <audio
          ref={audioRef}
          preload="none"
          src={point.audio ? `/audio/perturbed/${encodeURIComponent(point.audio)}` : undefined}
        />
      </div>

      <p className="adv__note muted">
        {damaged ? (
          <>
            Reading recomputed from the damaged audio against this driver’s own untouched
            baseline — the other clips in the session keep their real values, so this is the
            same leave-one-out treatment a real clip gets. Baseline was{' '}
            <strong>{grid.baseline.label}</strong> at {pct(grid.baseline.confidence)}.
          </>
        ) : (
          <>
            Sliders at rest: this is the clip’s reading before any damage. Drag one and watch
            the confidence fall — the system is supposed to stop answering before it starts
            guessing.
          </>
        )}
      </p>

      {/* Two panels showing the same clip at different confidences is the kind of thing a
          judge catches, so it is stated rather than left to be noticed. The grid runs the
          prosody and SER channels only: the ASR cross-check needs a transcript, and a
          transcript of 0 dB noise is not something we have. Holding the CLEAN agreement
          score across every damaged variant would have closed the gap by inventing the one
          number the damage should have destroyed. */}
      {clip?.fusion && clip.fusion.confidence !== grid.baseline.confidence && (
        <p className="adv__channels muted">
          Driver state reads {pct(clip.fusion.confidence)} for this clip and this panel reads{' '}
          {pct(grid.baseline.confidence)} at rest. The difference is the ASR agreement
          channel, which is not in this grid — it needs a transcript, and there is no honest
          transcript of a clip buried in noise. Every point here, including rest, is scored
          the same way, so the slope is comparable even though the intercept is not.
        </p>
      )}
    </div>
  )
}
