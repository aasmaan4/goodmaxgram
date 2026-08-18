import { useEffect, useMemo, useState } from 'react'
import { loadField, loadRadio, positionsAt, activeRadio } from '../lib/field'
import { makeProjection, outlinePath } from '../lib/track'
import { teamColor } from '../lib/f1'
import { QUADRANT } from '../lib/format'
import { toEpoch, elapsed } from '../lib/replay'

/**
 * The race, from the radio's point of view.
 *
 * Every car on the grid, moving on the real traced circuit, driven entirely by the replay
 * clock that already exists (lib/useReplay.js). This component owns no timer and no
 * animation loop — it is a pure function of `replay.now`, which is why it stays smooth at
 * 600x and why scrubbing backwards works for free.
 *
 * THE HONEST BIT, and the reason this is worth building at all. The 2024 Hungarian GP has
 * 144 radio calls across twenty drivers. We have scored 32. So:
 *
 *   - a SCORED call lights the car in its quadrant colour, with the label and confidence
 *   - every OTHER call lights the car neutral grey and says "not analysed"
 *
 * The grey is deliberate. It shows the density of what we actually read against the
 * density of what happened, in one glance, without a word of explanation — and it makes it
 * impossible to mistake this for a tool claiming to read the whole grid.
 */

const CAR_R = 5
const RING_R = 13

export default function RaceSim({
  raceId,
  outline = [],
  raceClips = [],
  replay,
  selectedId,
  onSelect,
}) {
  const [field, setField] = useState(null)
  const [radio, setRadio] = useState(null)
  const [error, setError] = useState(null)

  // Lazy: the ~1 MB buffer is fetched the first time Race Simulation is opened, never on
  // the dashboard's first paint.
  useEffect(() => {
    if (!raceId) return undefined
    let cancelled = false
    setError(null)
    Promise.all([loadField(raceId), loadRadio(raceId)])
      .then(([f, r]) => {
        if (cancelled) return
        setField(f)
        setRadio(r)
      })
      .catch((e) => !cancelled && setError(String(e.message ?? e)))
    return () => {
      cancelled = true
    }
  }, [raceId])

  /**
   * The circuit, from the field buffer when it is there and the session fixture otherwise.
   *
   * `track_outline` in the fixture is pooled from the +/-6 s windows around each scored
   * radio call, so it draws whatever sector the driver happened to talk in and leaves the
   * rest of the lap dotted — a race with few clips gets a visibly thinner circuit. The
   * field manifest carries an outline derived from every car's position across the whole
   * race instead (scripts/18_fetch_field.py, derive_outline), which is the same track
   * measured ~250,000 times rather than ~800, and it is already downloaded by the time
   * this renders.
   *
   * The fallback matters: a race packed before the outline existed still has a manifest
   * without one, and it should draw the old map rather than nothing.
   */
  const circuit = field?.outline?.length ? field.outline : outline
  const fromField = Boolean(field?.outline?.length)

  const projection = useMemo(() => makeProjection(circuit, 900), [circuit])
  const track = useMemo(
    () => (projection ? outlinePath(circuit, projection) : ''),
    [circuit, projection]
  )

  /**
   * One merged radio timeline for the whole grid.
   *
   * A scored clip and a grid-wide radio row can be the same physical event recorded twice,
   * so they are matched on driver AND time (within 5 s) and the scored version wins.
   * Without this the same call would pulse twice — once in colour and once in grey — which
   * would read as two calls.
   *
   * Note what is NOT used here: the `driver_has_fixture` flag in radio__*.json. That flag
   * is driver-level (four drivers at Hungary have a fixture, so 69 of 144 calls are
   * theirs) while only 32 calls are actually scored. Colouring from it would light 37
   * calls we cannot read.
   */
  const events = useMemo(() => {
    const scored = raceClips
      .map((c) => ({
        key: c.clip_id,
        at: toEpoch(c.message_timestamp_utc),
        driver_number: c.driver_number,
        clip: c,
      }))
      .filter((e) => e.at !== null)

    const isDuplicate = (row, at) =>
      scored.some((s) => s.driver_number === row.driver_number && Math.abs(s.at - at) < 5000)

    const plain = (radio?.calls ?? [])
      .map((row) => ({ row, at: toEpoch(row.date) }))
      .filter(({ row, at }) => at !== null && !isDuplicate(row, at))
      .map(({ row, at }, i) => ({
        key: `plain-${i}`,
        at,
        driver_number: row.driver_number,
        clip: null,
      }))

    return [...scored, ...plain].sort((a, b) => a.at - b.at)
  }, [raceClips, radio])

  if (error) {
    return (
      <p className="muted racesim__empty">
        No field data for this race. Run <code>make field</code> to fetch and pack it — the
        dashboard is unaffected. ({error})
      </p>
    )
  }
  if (!field || !projection) {
    return <p className="muted racesim__empty">Loading the field…</p>
  }

  const scoredCount = events.filter((e) => e.clip).length

  /**
   * Start at the first instant that HAS positions, not at the replay window's start.
   *
   * The replay window opens at the earliest lap or radio timestamp, and grid radio runs
   * from ~29 minutes before lights out at Hungary. There are no cars on track then — they
   * are in the garage, so the tracking feed has nothing and the packer wrote nulls. The
   * dashboard is the right place for that radio; the map would just be an empty circuit
   * for half an hour, and the fix is to start where the data starts rather than to invent
   * positions for cars that were parked.
   */
  const startRace = () => {
    replay.enter()
    replay.seek(field.t0_epoch)
  }

  const before = events.filter((e) => e.at < field.t0_epoch).length

  if (!replay.active || replay.now === null) {
    return (
      <div className="racesim__prompt">
        <button type="button" className="replay__enter" onClick={startRace}>
          ▶ Start the race
        </button>
        <p className="muted">
          {field.drivers.length} cars on real position data, with the radio arriving when it
          actually did — {events.length} calls, {scoredCount} of them scored.
          {before > 0 && (
            <>
              {' '}Starts at the formation lap, where the position feed starts. {before} calls
              happen before that, with the cars in the garage — they are on the dashboard
              timeline, but there is no car on track to put them on.
            </>
          )}
          <br />
          <kbd>Space</kbd> to pause.
        </p>
      </div>
    )
  }

  const now = replay.now
  const cars = positionsAt(field, now)
  const lit = activeRadio(events, now, replay.speed)
  const litByDriver = new Map(lit.map((e) => [e.driver_number, e]))
  const onTrack = cars.filter((c) => c.visible)
  const { W, H, px, py } = projection

  return (
    <div className="racesim">
      <div className="racesim__head">
        <span className="racesim__clock num">
          {replay.window ? elapsed(now, replay.window.start) : '--:--'}
        </span>
        <span className="racesim__lap num">
          {replay.currentLap ? `LAP ${replay.currentLap.lap_number}` : 'GRID'}
        </span>
        <span className="racesim__count num muted">{onTrack.length} on track</span>
      </div>

      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="racesim__svg"
        role="img"
        aria-label={`Race simulation: ${onTrack.length} cars on track`}
      >
        {/* Same two-pass circuit as the static map: a wide dark bed under a narrow light
            line. Already tuned to survive a screenshare encode. */}
        <path d={track} className="trackmap__bed" strokeLinecap="round" fill="none" />
        <path d={track} className="trackmap__track" strokeLinecap="round" fill="none" />

        {cars.map((car) => {
          // A car with no position is in the garage, the pit lane or retired. It is not
          // drawn — see the null policy in scripts/18_fetch_field.py.
          if (!car.visible) return null

          const event = litByDriver.get(car.driver_number)
          const quadrant = event?.clip ? QUADRANT[event.clip.label] ?? QUADRANT.UNCERTAIN : null
          const selected = event?.clip && event.clip.clip_id === selectedId

          return (
            <g
              key={car.driver_number}
              className={
                `racesim__car${car.analysed ? ' is-analysed' : ''}` +
                `${event ? ' is-talking' : ''}${event?.clip ? ' is-scored' : ''}`
              }
              transform={`translate(${px(car.x).toFixed(1)} ${py(car.y).toFixed(1)})`}
              onClick={() => event?.clip && onSelect?.(event.clip.clip_id)}
              tabIndex={event?.clip ? 0 : -1}
              role={event?.clip ? 'button' : undefined}
              aria-label={
                `${car.acronym}` +
                (event
                  ? `, on the radio${event.clip ? `, ${event.clip.label}` : ', not analysed'}`
                  : '')
              }
              onKeyDown={(e) => {
                if ((e.key === 'Enter' || e.key === ' ') && event?.clip) {
                  e.preventDefault()
                  onSelect(event.clip.clip_id)
                }
              }}
            >
              {event && (
                <circle
                  r={RING_R}
                  className="racesim__ring"
                  style={{ stroke: quadrant?.color ?? 'var(--ink-3)' }}
                  fill="none"
                />
              )}
              <circle r={selected ? CAR_R + 2 : CAR_R} fill={teamColor(car.team_name)}
                      className="racesim__dot" />
              <text x={CAR_R + 4} y="4" className="racesim__acronym num">{car.acronym}</text>
            </g>
          )
        })}
      </svg>

      {/* The callout rail. Tethering a text box to a moving dot is unreadable at speed and
          impossible to keep inside the viewBox, so the calls stack beside the map and the
          car carries only its ring. */}
      <ol className="racesim__calls" aria-live="polite">
        {lit.length === 0 && <li className="muted racesim__quiet">Channel quiet</li>}
        {lit
          .slice()
          .reverse()
          .map((event) => {
            const car = cars.find((c) => c.driver_number === event.driver_number)
            const quadrant = event.clip ? QUADRANT[event.clip.label] ?? QUADRANT.UNCERTAIN : null
            return (
              <li
                key={event.key}
                className={`racesim__call${event.clip ? ' is-scored' : ''}`}
                style={quadrant ? { '--q': quadrant.color } : undefined}
              >
                <span className="racesim__call-driver num"
                      style={{ color: teamColor(car?.team_name) }}>
                  {car?.acronym ?? `#${event.driver_number}`}
                </span>
                {event.clip ? (
                  <>
                    <span className="racesim__call-label">{event.clip.label}</span>
                    <span className="racesim__call-conf num">
                      {event.clip.confidence == null
                        ? '—'
                        : `${Math.round(event.clip.confidence * 100)}%`}
                    </span>
                  </>
                ) : (
                  <span className="racesim__call-plain muted">RADIO — not analysed</span>
                )}
              </li>
            )
          })}
      </ol>

      <p className="racesim__note muted">
        Circuit traced from {circuit.length.toLocaleString()} OpenF1 position samples
        {fromField
          ? ', pooled from every car across the whole race'
          : ', pooled from the windows around each scored call'}
        . Cars are
        real <code>location</code> data resampled to {field.hz} Hz and interpolated between
        samples; where samples are more than {field.max_gap_s}s apart the car is hidden rather
        than guessed. In this corpus that happens when the position feed stops at the end of the
        session — the pit lane stays tracked, so a stopping car slows rather than vanishing.{' '}
        {scoredCount} of {events.length} radio calls in this session have a reading; the rest show
        that a call happened and nothing more.
      </p>
    </div>
  )
}
