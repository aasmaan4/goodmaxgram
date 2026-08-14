import { COMPOUND, lapTime, num } from '../lib/format'

/**
 * Race context for the selected clip's lap.
 *
 * Present so that "elevated arousal" can be read against what was actually happening.
 * When the lap is confounded the strip says so first and loudest — an alert whose lap is
 * not attributable must not be read as evidence.
 */
export default function ContextStrip({ context, confounded, lapNumber }) {
  if (!context) return null

  // A clip whose message_timestamp falls outside every lap window gets no lap number,
  // so there is genuinely no race context to show. Nine em dashes reads as a broken
  // panel; saying why reads as an instrument that knows what it does not know.
  if (lapNumber == null) {
    return (
      <p className="ctx__empty muted">
        This clip has no lap assignment — its timestamp falls outside the timed laps, so
        there is no telemetry to line it up against. The voice analysis above is
        unaffected; only the race context is missing.
      </p>
    )
  }

  const compound = COMPOUND[(context.compound ?? '').toUpperCase()]
  const items = [
    { label: 'Lap time', value: lapTime(context.lap_duration) },
    {
      label: 'Δ to median',
      value:
        context.lap_delta == null
          ? '—'
          : `${context.lap_delta >= 0 ? '+' : ''}${context.lap_delta.toFixed(3)}`,
    },
    { label: 'Position', value: context.position == null ? '—' : `P${context.position}` },
    { label: 'Gap ahead', value: num(context.gap_ahead, 3, 's') },
    { label: 'Tyre age', value: context.tyre_age == null ? '—' : `${context.tyre_age} laps` },
    { label: 'Track temp', value: num(context.track_temp, 1, '°C') },
    { label: 'Air temp', value: num(context.air_temp, 1, '°C') },
    { label: 'Flag', value: context.active_flag ?? '—' },
  ]

  return (
    <div className="ctx">
      {confounded && (
        <p className="ctx__warn">
          <strong>Lap confounded.</strong> Safety car, rain, or a pit stop on this lap — the
          lap delta is not attributable to driver state.
        </p>
      )}

      <div className="ctx__grid">
        {compound && (
          <div className="ctx__item">
            <span className="label">Compound</span>
            <span className="ctx__value ctx__compound" style={{ '--c': compound.color }}>
              <i className="ctx__tyre" aria-hidden="true">{compound.letter}</i>
              {context.compound}
            </span>
          </div>
        )}
        {items.map((item) => (
          <div className="ctx__item" key={item.label}>
            <span className="label">{item.label}</span>
            <span className="ctx__value num">{item.value}</span>
          </div>
        ))}
      </div>

      {context.under_pressure && (
        <p className="ctx__note muted">
          Under pressure — gap ahead below 1.0s. Elevated arousal here may be a battle for
          position rather than driver state.
        </p>
      )}

      {/* An on-track position change near the call. This is timing data, not audio, so it
          corroborates a voice reading instead of restating it — the same independence
          argument as brake variance. The sign is what carries the meaning: an overtake
          BEFORE the radio is a candidate trigger for it, one after is a different story. */}
      {context.overtake_nearby && (
        <p className="ctx__note ctx__note--overtake">
          <strong>
            {context.overtake_nearby.direction === 'made' ? 'Passed' : 'Was passed by'} car
            #{context.overtake_nearby.other_driver_number}
          </strong>{' '}
          {context.overtake_nearby.seconds_after_radio >= 0
            ? `${context.overtake_nearby.seconds_after_radio}s after this call`
            : `${Math.abs(context.overtake_nearby.seconds_after_radio)}s before this call`}
          {context.overtake_nearby.position != null && ` · to P${context.overtake_nearby.position}`}
          . On-track position change from timing, independent of the audio.
        </p>
      )}
    </div>
  )
}
