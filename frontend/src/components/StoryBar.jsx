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
export default function StoryBar({ clips, onSelect, active, onEnter, onExit }) {
  const [index, setIndex] = useState(0)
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
    },
    [beats, onSelect]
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
    if (beats.length) onSelect(beats[0].clip_id)
  }, [beats, onEnter, onSelect])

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
        step(1)
      }
      if (event.key === 'ArrowLeft') {
        event.preventDefault()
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
        <button type="button" className="story__nav" onClick={() => step(-1)}
                disabled={index === 0} aria-label="Previous moment">←</button>
        <button type="button" className="story__nav" onClick={() => step(1)}
                disabled={index === beats.length - 1} aria-label="Next moment">→</button>
        <span className="story__spacer" />
        <button type="button" className="story__nav story__nav--exit" onClick={onExit}>
          Exit <kbd>S</kbd>
        </button>
      </div>
    </div>
  )
}
