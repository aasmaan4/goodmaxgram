import { elapsed, SPEEDS, toEpoch } from '../lib/replay'

/**
 * Replay Mode transport. Issue #11.
 *
 * Modelled on a broadcast director's controls rather than a video player: the scrub track
 * carries the radio calls as ticks, so a viewer can see where the session's few moments
 * actually are before deciding where to jump. On a 70-lap race with 8 driver clips, a
 * featureless progress bar would be almost entirely empty.
 */
export default function ReplayBar({ replay, clips = [] }) {
  const { active, playing, speed, pauseOnAlert, now, window: span, currentLap, firedAt } = replay

  if (!replay.available) return null

  if (!active) {
    return (
      <div className="replay replay--off">
        <button type="button" className="replay__enter" onClick={replay.enter}>
          ▶ Replay session
        </button>
        <span className="muted replay__hint">
          Play the race in accelerated time — radio arrives when it actually did
        </span>
      </div>
    )
  }

  const progress = span ? ((now - span.start) / (span.end - span.start)) * 100 : 0

  return (
    <div className="replay" role="group" aria-label="Replay transport">
      <button
        type="button"
        className="replay__play"
        onClick={replay.toggle}
        aria-label={playing ? 'Pause replay' : 'Play replay'}
      >
        {playing ? '❚❚' : '▶'}
      </button>

      <span className="replay__clock num" aria-live="off">
        {span ? elapsed(now, span.start) : '--:--'}
      </span>

      <span className="replay__lap num">
        {currentLap ? `LAP ${currentLap.lap_number}` : 'GRID'}
      </span>

      <div className="replay__track">
        <input
          type="range"
          min={span?.start ?? 0}
          max={span?.end ?? 1}
          step={1000}
          value={now ?? 0}
          onChange={(event) => replay.seek(Number(event.target.value))}
          aria-label="Scrub session"
        />
        <span className="replay__fill" style={{ width: `${progress}%` }} aria-hidden="true" />
        {/* One tick per radio call. This is the map of the session — everything between
            the ticks is silence, and showing that is honest about how little data there
            is, which the caveat elsewhere also says in words. */}
        {span &&
          clips.map((clip) => {
            const at = toEpoch(clip.message_timestamp_utc)
            if (at === null) return null
            const left = ((at - span.start) / (span.end - span.start)) * 100
            const arrived = at <= now
            return (
              <span
                key={clip.clip_id}
                className={`replay__tick${arrived ? ' is-arrived' : ''}${
                  clip.clip_id === firedAt ? ' is-fired' : ''
                }`}
                style={{ left: `${left}%` }}
                title={`Lap ${clip.lap_number ?? '—'} · ${clip.label}`}
                aria-hidden="true"
              />
            )
          })}
      </div>

      <div className="replay__speeds" role="group" aria-label="Replay speed">
        {SPEEDS.map((value) => (
          <button
            key={value}
            type="button"
            className={`replay__speed${value === speed ? ' is-on' : ''}`}
            onClick={() => replay.setSpeed(value)}
            aria-pressed={value === speed}
          >
            {value}×
          </button>
        ))}
      </div>

      <label className="replay__toggle">
        <input
          type="checkbox"
          checked={pauseOnAlert}
          onChange={(event) => replay.setPauseOnAlert(event.target.checked)}
        />
        Pause on alert
      </label>

      <button type="button" className="replay__exit" onClick={replay.exit}>
        Exit
      </button>
    </div>
  )
}
