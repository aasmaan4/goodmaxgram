import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import NavRail from './NavRail'
import { teamColor } from '../lib/f1'
import { QUADRANT } from '../lib/format'
import { elapsed, sessionWindow, SPEEDS, toEpoch } from '../lib/replay'
import { positionsAt } from '../lib/useGrid'

/**
 * Race Mode — the whole grid, moving, on one circuit.
 *
 * Every car here is real OpenF1 position data (scripts/19_fetch_grid_positions.py)
 * resampled to 2 Hz; the clock interpolates between two real samples and HIDES a car
 * across a gap wider than the fixture's `gap_hide_s` (see lib/useGrid.js). A car in the
 * pit lane or retired therefore vanishes instead of sliding along a path it never drove —
 * the same refusal to fabricate telemetry that the rest of this project runs on.
 *
 * The circuit is one continuous lap in time order (scripts/20_build_circuit.py), not the
 * point cloud the per-clip context yields, so it needs no ordering heuristic at all.
 *
 * The clock is local to this view rather than Replay Mode's: Replay's window is derived
 * from laps and radio, and this one has to cover the whole position feed, which starts
 * before the first radio call and ends after the last.
 */

const CAR_R = 5.5
const PAD = 44

function useRaceClock(window_) {
  const [now, setNow] = useState(null)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(SPEEDS[0])

  const frame = useRef(0)
  const last = useRef(0)
  const nowRef = useRef(null)
  const speedRef = useRef(speed)
  useEffect(() => { speedRef.current = speed }, [speed])
  useEffect(() => { nowRef.current = now }, [now])

  // Reset when the session changes, so switching race does not leave the clock parked
  // outside the new window where every car reads as absent.
  useEffect(() => {
    nowRef.current = window_?.start ?? null
    setNow(window_?.start ?? null)
    setPlaying(false)
  }, [window_?.start, window_?.end])

  const seek = useCallback((instant) => {
    if (!window_) return
    const clamped = Math.min(window_.end, Math.max(window_.start, instant))
    nowRef.current = clamped
    setNow(clamped)
  }, [window_])

  useEffect(() => {
    if (!playing || !window_) return undefined
    last.current = performance.now()
    let timer = 0
    let stopped = false

    // rAF while visible, a timer while hidden — rAF does not fire in a hidden document
    // at all, and both paths advance by MEASURED time so a throttled tab takes bigger
    // steps rather than falling behind. Same reasoning as lib/useReplay.js.
    const schedule = () => {
      if (stopped) return
      if (typeof document !== 'undefined' && document.hidden) {
        timer = setTimeout(() => tick(performance.now()), 250)
      } else {
        frame.current = requestAnimationFrame(tick)
      }
    }

    const tick = (stamp) => {
      if (stopped) return
      const realMs = stamp - last.current
      last.current = stamp
      const next = (nowRef.current ?? window_.start) + realMs * speedRef.current
      if (next >= window_.end) {
        nowRef.current = window_.end
        setNow(window_.end)
        setPlaying(false)
        return
      }
      nowRef.current = next
      setNow(next)
      schedule()
    }

    const onVisibility = () => {
      clearTimeout(timer)
      cancelAnimationFrame(frame.current)
      last.current = performance.now()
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

  const toggle = useCallback(() => {
    if (!window_) return
    if (!playing && (nowRef.current === null || nowRef.current >= window_.end)) seek(window_.start)
    setPlaying((p) => !p)
  }, [playing, window_, seek])

  return { now, playing, speed, setSpeed, seek, toggle }
}

export default function RaceMode({
  identity, clips = [], sessions = [], activeKey, sessionKeyOf, onChoose,
  onOpenPicker, grid, gridStatus, circuit, laps = [],
}) {
  const active = clips.find((c) => sessionKeyOf(c.identity) === activeKey)
  const raceId = active?.identity?.race_id
  const grandPrix = active?.identity?.grand_prix

  // Whole-grid position gives the best window; without it the session's own laps and radio
  // still define one, which is what lets the clock, the scrubber and the radio feed work on
  // a race whose positions have not been fetched.
  // Every radio call in this race, with the driver it belongs to — the right-hand feed,
  // the scrubber ticks and the on-track call markers all read from this.
  const raceClips = useMemo(() => {
    if (!raceId) return []
    return clips
      .filter((c) => c.identity.race_id === raceId)
      .map((c) => ({
        clip_id: c.identity.clip_id,
        acronym: c.identity.driver_acronym ?? c.identity.driver_id,
        team: c.identity.team_name,
        sessionKey: sessionKeyOf(c.identity),
        at: toEpoch(c.identity.message_timestamp_utc),
        message_timestamp_utc: c.identity.message_timestamp_utc,
        lap: c.identity.lap_number,
        lap_number: c.identity.lap_number,
        label: c.fusion.label,
        arousal: c.fusion.arousal,
        confidence: c.fusion.confidence,
        track_position: c.context?.track_position ?? null,
      }))
      .filter((c) => c.at !== null)
      .sort((a, b) => a.at - b.at)
  }, [clips, raceId, sessionKeyOf])

  const window_ = useMemo(() => {
    if (grid) {
      const start = Date.parse(grid.start_utc)
      const end = Date.parse(grid.end_utc)
      if (Number.isFinite(start) && Number.isFinite(end) && end > start) return { start, end }
    }
    return sessionWindow(laps, raceClips)
  }, [grid, laps, raceClips])

  const clock = useRaceClock(window_)

  const arrived = useMemo(() => {
    if (clock.now === null) return []
    return raceClips.filter((c) => c.at <= clock.now).slice(-14).reverse()
  }, [raceClips, clock.now])

  const cars = useMemo(
    () => (grid && clock.now !== null ? positionsAt(grid, clock.now) : []),
    [grid, clock.now]
  )

  // Bounds from the circuit when there is one, else from the cars themselves, so the map
  // frames the track rather than whatever happens to be on screen this instant.
  // Radio calls that have already come in, as points on the circuit. This is what the map
  // shows for a race whose whole-grid positions have not been fetched: real located calls
  // appearing as the clock reaches them, rather than an empty panel and a developer note.
  const placedCalls = useMemo(() => {
    if (grid || clock.now === null) return []
    return raceClips.filter((c) => c.track_position && c.at <= clock.now)
  }, [grid, raceClips, clock.now])

  const view = useMemo(() => {
    const pts = circuit?.length
      ? circuit
      : (cars.length ? cars.map((c) => [c.x, c.y])
                     : raceClips.filter((c) => c.track_position)
                                .map((c) => [c.track_position.x, c.track_position.y]))
    if (!pts.length) return null
    const xs = pts.map((p) => (Array.isArray(p) ? p[0] : p.x))
    const ys = pts.map((p) => (Array.isArray(p) ? p[1] : p.y))
    const x0 = Math.min(...xs), x1 = Math.max(...xs)
    const y0 = Math.min(...ys), y1 = Math.max(...ys)
    return { x0, y1, w: x1 - x0 || 1, h: y1 - y0 || 1 }
  }, [circuit, cars, raceClips])

  const currentLap = useMemo(() => {
    if (clock.now === null) return null
    let found = null
    for (const lap of laps) {
      const began = toEpoch(lap.date_start)
      if (began !== null && began <= clock.now) found = lap
    }
    return found
  }, [laps, clock.now])

  if (!raceId) return null

  const W = 1000
  const H = view ? Math.max(420, Math.round((W * view.h) / view.w)) : 520
  const px = (x) => PAD + ((x - (view?.x0 ?? 0)) / (view?.w ?? 1)) * (W - PAD * 2)
  const py = (y) => PAD + (((view?.y1 ?? 0) - y) / (view?.h ?? 1)) * (H - PAD * 2)

  const railClips = raceClips
    .filter((c) => c.sessionKey === activeKey)
    .map((c) => ({ clip_id: c.clip_id, lap_number: c.lap, label: c.label, arousal: c.arousal }))

  return (
    <div className="app app--race">
      <NavRail
        identity={identity}
        active="race"
        clips={railClips}
        onOpenPicker={onOpenPicker}
      />

      <div className="app__main">
        <div className="transport">
          <button type="button" className="transport__play" onClick={clock.toggle}
                  disabled={!window_} aria-label={clock.playing ? 'Pause' : 'Play'}>
            {clock.playing
              ? <svg viewBox="0 0 10 12" width="10" height="12" aria-hidden="true"><path d="M0 0h3v12H0zM7 0h3v12H7z" fill="currentColor"/></svg>
              : <svg viewBox="0 0 10 12" width="10" height="12" aria-hidden="true"><path d="M0 0l10 6-10 6z" fill="currentColor"/></svg>}
          </button>
          <span className="transport__clock num">
            {window_ && clock.now !== null ? elapsed(clock.now, window_.start) : '--:--'}
          </span>
          <span className="transport__lap num">
            {currentLap ? `LAP ${currentLap.lap_number}` : 'GRID'}
          </span>

          <div className="transport__scrub">
            <input
              type="range" min={window_?.start ?? 0} max={window_?.end ?? 1}
              value={clock.now ?? window_?.start ?? 0} disabled={!window_}
              onChange={(e) => clock.seek(Number(e.target.value))}
              aria-label="Scrub the session"
            />
            {window_ && raceClips.map((c) => (
              <i key={c.clip_id} className="transport__tick"
                 style={{ left: `${((c.at - window_.start) / (window_.end - window_.start)) * 100}%` }} />
            ))}
          </div>

          <div className="transport__speeds">
            {SPEEDS.map((s) => (
              <button key={s} type="button"
                      className={`transport__speed${clock.speed === s ? ' is-on' : ''}`}
                      onClick={() => clock.setSpeed(s)}>{s}×</button>
            ))}
          </div>
          <span className="transport__count num">
            {grid ? `${cars.length} on track` : `${placedCalls.length} calls placed`}
          </span>
        </div>

        <div className="race">
          <div className="race__map">
            {gridStatus === 'loading' && <p className="muted race__note">Loading position data…</p>}

            {view && (
              <svg viewBox={`0 0 ${W} ${H}`} className="race__svg" role="img"
                   aria-label={`Live circuit map, ${cars.length} cars on track`}>
                {circuit?.length > 0 && (
                  <>
                    <path d={circuit.map((p, i) => `${i ? 'L' : 'M'}${px(p[0]).toFixed(1)} ${py(p[1]).toFixed(1)}`).join('') + 'Z'}
                          className="race__bed" fill="none" strokeLinejoin="round" strokeLinecap="round" />
                    <path d={circuit.map((p, i) => `${i ? 'L' : 'M'}${px(p[0]).toFixed(1)} ${py(p[1]).toFixed(1)}`).join('') + 'Z'}
                          className="race__track" fill="none" strokeLinejoin="round" strokeLinecap="round" />
                  </>
                )}

                {/* No whole-grid positions for this race yet: plot the calls themselves,
                    appearing as the clock reaches each one. Real located radio, not a
                    stand-in for cars that were never tracked. */}
                {placedCalls.map((call) => (
                  <g key={call.clip_id} className="race__car">
                    <circle cx={px(call.track_position.x)} cy={py(call.track_position.y)} r={CAR_R + 1}
                            fill={(QUADRANT[call.label] ?? QUADRANT.UNCERTAIN).color}
                            className="race__dot" />
                    <text x={px(call.track_position.x) + 9} y={py(call.track_position.y) + 3.5}
                          className="race__acr">{call.acronym}</text>
                  </g>
                ))}

                {cars.map((car) => {
                  const isActive = car.acronym === identity?.driver_acronym
                  return (
                    <g key={car.driver_number} className="race__car">
                      <circle cx={px(car.x)} cy={py(car.y)} r={isActive ? CAR_R + 2.5 : CAR_R}
                              fill={teamColor(car.team_name)}
                              className={isActive ? 'race__dot is-active' : 'race__dot'} />
                      <text x={px(car.x) + 9} y={py(car.y) + 3.5} className="race__acr">
                        {car.acronym}
                      </text>
                    </g>
                  )
                })}
              </svg>
            )}

            <p className="race__caption muted">
              {grid ? (
                <>
                  Cars are real OpenF1 position samples resampled to {grid.hz} Hz and
                  interpolated between them; where samples sit more than {grid.gap_hide_s}s
                  apart the car is hidden rather than guessed — that is the pit lane and a
                  retirement.{' '}
                </>
              ) : (
                <>
                  Whole-grid car positions have not been fetched for this race yet, so the
                  map shows the radio calls themselves, appearing where and when each was
                  made. The circuit is one real lap. Nothing here is interpolated to stand in
                  for cars that were never tracked.{' '}
                </>
              )}
              {raceClips.length} radio calls in this race,{' '}
              {raceClips.filter((c) => c.label !== 'UNCERTAIN').length} of them carrying a
              reading.
            </p>
          </div>

          <div className="race__feed">
            <div className="race__feedhead">
              <span className="panel__title">Radio</span>
              <span className="panel__meta muted num">{arrived.length} so far</span>
            </div>
            <ul className="race__feedlist">
              {arrived.map((c) => {
                const quadrant = QUADRANT[c.label] ?? QUADRANT.UNCERTAIN
                return (
                  <li key={c.clip_id}>
                    <button type="button" className="race__feedrow"
                            style={{ '--team': teamColor(c.team) }}
                            onClick={() => onChoose(c.sessionKey)}>
                      <span className="race__feedacr num">{c.acronym}</span>
                      <span className="race__feedstate num" style={{ color: quadrant.color }}>
                        {c.label}
                      </span>
                      <span className="race__feedconf num muted">
                        {c.confidence != null ? `${Math.round(c.confidence * 100)}%` : ''}
                      </span>
                    </button>
                  </li>
                )
              })}
              {!arrived.length && (
                <li className="muted race__note">
                  {clock.playing ? 'No radio yet.' : 'Press play — radio arrives when it actually did.'}
                </li>
              )}
            </ul>
          </div>
        </div>
      </div>
    </div>
  )
}
