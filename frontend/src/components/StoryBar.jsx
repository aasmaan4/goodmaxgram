import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { STORY } from '../lib/story'

/**
 * Story Mode transport. Owns a cursor into STORY and nothing else — selecting a clip is
 * the host's job, exactly as ReplayBar defers selection to App.
 *
 * Beats whose clip is not present in the loaded fixtures are dropped rather than rendered
 * as a dead step. That keeps the demo honest on a partial `make score`, where a beat might
 * point at a clip nobody has generated yet.
 */

// Long enough to read the caption, hear the clip, and look at the panel it points to.
// Shorter than this and the auto-advance outruns the evidence it just scrolled to.
const BEAT_MS = 18000
export default function StoryBar({ clips, onSelect, onBeat, active, onEnter, onExit }) {
  const [index, setIndex] = useState(0)
  // Auto-advance. The demo is presenter-driven over a screenshare, so this is a safety
  // net rather than the main path: if the presenter fumbles, or Q&A runs long and the
  // screen still needs to be saying something, the tour keeps making its own argument. It
  // also lets the whole thing be recorded in one unattended take (HANDOVER task #0).
  const [auto, setAuto] = useState(false)
  const indexRef = useRef(0)

  const beats = useMemo(() => {
    const known = new Set(clips.map((c) => c.clip_id))
    return STORY.filter((beat) => known.has(beat.clip_id))
  }, [clips])

  const go = useCallback(
    (next) => {
      if (!beats.length) return
      const clamped = Math.max(0, Math.min(beats.length - 1, next))
      indexRef.current = clamped
      setIndex(clamped)
      onSelect(beats[clamped].clip_id)
      onBeat?.(beats[clamped])
    },
    [beats, onSelect, onBeat]
  )

  // `go` is absolute, so a relative step has to read the CURRENT position. Reading it from
  // the `index` state variable closes over whatever it was when the handler was built, and
  // two advances inside one React batch then both compute from the same starting point —
  // four rapid clicks moved the story exactly one beat. A ref is not subject to batching,
  // so holding the arrow key or clicking fast advances once per press, as it reads.
  const step = useCallback((delta) => go(indexRef.current + delta), [go])

  const enter = useCallback(() => {
    onEnter()
    indexRef.current = 0
    setIndex(0)
    if (beats.length) {
      onSelect(beats[0].clip_id)
      onBeat?.(beats[0])
    }
  }, [beats, onEnter, onSelect, onBeat])

  // Stop at the last beat rather than looping. A tour that silently restarts leaves a
  // viewer unsure whether they have seen the end, and the last beat IS the argument.
  useEffect(() => {
    if (!active || !auto) return undefined
    const timer = setInterval(() => {
      if (indexRef.current >= beats.length - 1) {
        setAuto(false)
        return
      }
      step(1)
    }, BEAT_MS)
    return () => clearInterval(timer)
  }, [active, auto, beats.length, step])

  // Leaving the tour must not leave a timer running against a bar nobody is looking at.
  useEffect(() => {
    if (!active) setAuto(false)
  }, [active])

  useEffect(() => {
    const onKey = (event) => {
      if (event.target.matches?.('input, textarea, select')) return
      if (event.metaKey || event.ctrlKey) return
      if (event.key === 's') {
        event.preventDefault()
        active ? onExit() : enter()
        return
      }
      if (!active) return
      // Left/right rather than up/down: the tower already owns the vertical axis, and a
      // story is a horizontal thing. Enter advances too, because that is what a presenter
      // reaches for with a clicker in their hand.
      if (event.key === 'ArrowRight' || event.key === 'Enter') {
        event.preventDefault()
        setAuto(false)
        step(1)
      }
      if (event.key === 'ArrowLeft') {
        event.preventDefault()
        setAuto(false)
        step(-1)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [active, enter, step, onExit])

  if (!beats.length) return null

  if (!active) {
    return (
      <div className="story story--off">
        <button type="button" className="story__enter" onClick={enter}>
          ▶ Guided tour <kbd>S</kbd>
        </button>
        <span className="muted story__hint">
          {beats.length} moments, in the order that makes the argument.
        </span>
      </div>
    )
  }

  const beat = beats[index]
  return (
    <div className="story story--on">
      <div className="story__head">
        <span className="story__step num">
          {index + 1}/{beats.length}
        </span>
        <strong className="story__title">{beat.title}</strong>
        <span className="story__lap num">Lap {beat.lap}</span>
      </div>

      {/* Caption before controls, at every width. When the nav sat on the heading row it
          wrapped below the title on narrow screens, so the reading order became
          heading -> buttons -> explanation: you were offered "next" before you were told
          what you were looking at. */}
      <p className="story__caption">{beat.caption}</p>

      <div className="story__controls">
        <button type="button" className="story__nav" onClick={() => { setAuto(false); step(-1) }}
                disabled={index === 0} aria-label="Previous moment">←</button>
        <button type="button" className="story__nav" onClick={() => { setAuto(false); step(1) }}
                disabled={index === beats.length - 1} aria-label="Next moment">→</button>
        {/* Any manual step above turns auto off — the presenter has taken the wheel back,
            and a timer firing over the top of that is the worst thing this could do. */}
        <button type="button" className={`story__nav story__auto${auto ? ' is-on' : ''}`}
                onClick={() => setAuto((v) => !v)}
                disabled={index === beats.length - 1 && !auto}
                aria-pressed={auto}>
          {auto ? '❚❚ Auto' : '▶ Auto'}
        </button>
        <span className="story__spacer" />
        <button type="button" className="story__nav story__nav--exit" onClick={onExit}>
          Exit <kbd>S</kbd>
        </button>
      </div>
    </div>
  )
}
