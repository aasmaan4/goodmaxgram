import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { arrivalsBetween, clipsUpTo, isAlerting, lapAt, sessionWindow, SPEEDS } from './replay'

/**
 * Drives Replay Mode. Issue #11.
 *
 * The clock advances by MEASURED elapsed time, never by a fixed step per tick. A stall
 * then costs a frame, not a desynchronised session — with a fixed step, any hitch
 * silently slows the race down and the lap counter stops matching the radio.
 *
 * Scheduling is requestAnimationFrame while the document is visible and a timer while it
 * is not, because **rAF does not fire in a hidden document at all**. That is not a
 * hypothetical: this froze at 00:00 the first time it was driven in a headless browser,
 * and the same freeze would hit a presenter who switches to their slides and back.
 * Because both paths advance by measured time, the hidden path stays accurate even when
 * the browser throttles its timers to once a second — it simply takes bigger steps.
 *
 * Pause-on-alert is the reason this exists at all: the replay stops itself exactly on the
 * moment worth listening to, so the demo does not depend on anyone's timing.
 */
export function useReplay(laps, clips, { onSelect } = {}) {
  const [active, setActive] = useState(false)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(SPEEDS[0])
  const [pauseOnAlert, setPauseOnAlert] = useState(true)
  const [now, setNow] = useState(null)
  const [firedAt, setFiredAt] = useState(null)

  const window_ = useMemo(() => sessionWindow(laps, clips), [laps, clips])

  // Refs, not state, for anything the animation frame reads: the frame callback closes
  // over its values once, and a stale `speed` there would ignore the speed control.
  const frame = useRef(0)
  const lastTick = useRef(0)
  const nowRef = useRef(null)
  const speedRef = useRef(speed)
  const pauseRef = useRef(pauseOnAlert)
  const clipsRef = useRef(clips)
  const selectRef = useRef(onSelect)

  useEffect(() => { speedRef.current = speed }, [speed])
  useEffect(() => { pauseRef.current = pauseOnAlert }, [pauseOnAlert])
  useEffect(() => { clipsRef.current = clips }, [clips])
  useEffect(() => { selectRef.current = onSelect }, [onSelect])
  useEffect(() => { nowRef.current = now }, [now])

  const seek = useCallback((instant) => {
    if (!window_) return
    const clamped = Math.min(window_.end, Math.max(window_.start, instant))
    nowRef.current = clamped
    setNow(clamped)
  }, [window_])

  const stop = useCallback(() => {
    setPlaying(false)
    cancelAnimationFrame(frame.current)
  }, [])

  const start = useCallback(() => {
    if (!window_) return
    // Restarting from the very end would look like a frozen replay, so wrap to the top.
    if (nowRef.current === null || nowRef.current >= window_.end) seek(window_.start)
    setFiredAt(null)
    setPlaying(true)
  }, [window_, seek])

  const enter = useCallback(() => {
    if (!window_) return
    setActive(true)
    seek(window_.start)
    setFiredAt(null)
  }, [window_, seek])

  const exit = useCallback(() => {
    stop()
    setActive(false)
    setNow(null)
    setFiredAt(null)
  }, [stop])

  useEffect(() => {
    if (!playing || !window_) return undefined
    lastTick.current = performance.now()
    let timer = 0
    let stopped = false

    // rAF while visible, a timer while hidden. HIDDEN_STEP_MS is what we ask for;
    // browsers may throttle it to ~1s, which is fine — the step size is measured, not
    // assumed, so a slow tick is a big jump rather than a slow race.
    const HIDDEN_STEP_MS = 250
    const schedule = () => {
      if (stopped) return
      if (typeof document !== 'undefined' && document.hidden) {
        timer = setTimeout(() => tick(performance.now()), HIDDEN_STEP_MS)
      } else {
        frame.current = requestAnimationFrame(tick)
      }
    }

    const tick = (timestamp) => {
      if (stopped) return
      const realMs = timestamp - lastTick.current
      lastTick.current = timestamp
      const previous = nowRef.current ?? window_.start
      const next = previous + realMs * speedRef.current

      // Radio that lands inside this step. Checked against the step rather than against a
      // "seen" set, so scrubbing back and replaying re-arms the same alert.
      const arrivals = arrivalsBetween(clipsRef.current, previous, next)
      const alerting = arrivals.filter(isAlerting)
      const newest = arrivals[arrivals.length - 1]
      if (newest) selectRef.current?.(newest.clip_id)

      if (next >= window_.end) {
        nowRef.current = window_.end
        setNow(window_.end)
        setPlaying(false)
        return
      }

      if (alerting.length && pauseRef.current) {
        const at = alerting[alerting.length - 1]
        nowRef.current = next
        setNow(next)
        setFiredAt(at.clip_id)
        setPlaying(false)
        return
      }

      nowRef.current = next
      setNow(next)
      schedule()
    }

    // Re-arm the moment visibility changes, so returning to the tab does not wait out a
    // timer that was already pending, and leaving it does not strand a frame that will
    // never fire.
    const onVisibility = () => {
      clearTimeout(timer)
      cancelAnimationFrame(frame.current)
      lastTick.current = performance.now()
      schedule()
    }
    document.addEventListener('visibilitychange', onVisibility)

    schedule()
    return () => {
      stopped = true
      document.removeEventListener('visibilitychange', onVisibility)
      clearTimeout(timer)
      cancelAnimationFrame(frame.current)
    }
  }, [playing, window_])

  const visibleClips = useMemo(
    () => (active && now !== null ? clipsUpTo(clips, now) : clips),
    [active, now, clips]
  )

  const visibleLaps = useMemo(() => {
    if (!active || now === null) return laps
    return laps.filter((lap) => {
      const started = Date.parse(lap.date_start)
      return Number.isFinite(started) ? started <= now : false
    })
  }, [active, now, laps])

  return {
    available: Boolean(window_),
    active, playing, speed, pauseOnAlert, now, firedAt,
    window: window_,
    currentLap: active && now !== null ? lapAt(laps, now) : null,
    visibleClips,
    visibleLaps,
    enter, exit, start, stop, seek,
    setSpeed, setPauseOnAlert,
    toggle: () => (playing ? stop() : start()),
  }
}
