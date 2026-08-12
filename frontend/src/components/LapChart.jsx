import { COMPOUND, lapTime } from '../lib/format'
import { QUADRANT } from '../lib/format'

/**
 * Lap times across the session, with radio moments marked on the same axis.
 *
 * The point of putting them on one axis is the project's central question: does elevated
 * arousal sit near lap degradation? The chart shows the co-occurrence and refuses to
 * assert more than that — the correlation engine (#8) is not built, and nothing here
 * implies a fitted relationship.
 */

const H = 190
const PAD_L = 52
const PAD_B = 26
const PAD_T = 12

export default function LapChart({ laps = [], clips = [], selectedId, onSelect }) {
  const timed = laps.filter((l) => l.lap_duration != null)
  if (!timed.length) {
    return <p className="muted">No lap timing for this session.</p>
  }

  const width = Math.max(760, laps.length * 13)
  const maxLap = Math.max(...laps.map((l) => l.lap_number))
  const durations = timed.map((l) => l.lap_duration)
  // Trim the tail so one safety-car lap doesn't flatten the whole chart.
  const sorted = [...durations].sort((a, b) => a - b)
  const lo = sorted[0]
  const hi = sorted[Math.floor(sorted.length * 0.92)] ?? sorted[sorted.length - 1]
  const span = Math.max(hi - lo, 0.5)

  const x = (lap) => PAD_L + ((lap - 1) / Math.max(maxLap - 1, 1)) * (width - PAD_L - 16)
  const y = (d) => {
    const clamped = Math.max(lo, Math.min(hi, d))
    return PAD_T + (1 - (clamped - lo) / span) * (H - PAD_T - PAD_B)
  }

  const path = timed
    .map((l, i) => `${i === 0 ? 'M' : 'L'}${x(l.lap_number).toFixed(1)},${y(l.lap_duration).toFixed(1)}`)
    .join(' ')

  const stints = []
  laps.forEach((lap) => {
    const last = stints[stints.length - 1]
    if (last && last.compound === lap.compound) last.end = lap.lap_number
    else stints.push({ compound: lap.compound, start: lap.lap_number, end: lap.lap_number })
  })

  return (
    <div className="lapchart scroll-x">
      <svg width={width} height={H + 34} className="lapchart__svg" role="img"
           aria-label="Lap times across the session with radio messages marked">
        {[0, 0.5, 1].map((t) => (
          <g key={t}>
            <line x1={PAD_L} y1={PAD_T + t * (H - PAD_T - PAD_B)} x2={width - 16}
                  y2={PAD_T + t * (H - PAD_T - PAD_B)} stroke="var(--line)" strokeWidth="1" />
            <text x={PAD_L - 8} y={PAD_T + t * (H - PAD_T - PAD_B) + 4}
                  className="lapchart__tick num" textAnchor="end">
              {lapTime(hi - t * span)}
            </text>
          </g>
        ))}

        {laps
          .filter((l) => l.active_flag && l.active_flag !== 'GREEN')
          .map((l) => (
            <rect key={`flag-${l.lap_number}`} x={x(l.lap_number) - 5} y={PAD_T}
                  width={10} height={H - PAD_T - PAD_B}
                  fill="var(--sector-yellow)" opacity="0.14" />
          ))}

        <path d={path} fill="none" stroke="var(--ink-3)" strokeWidth="1.5"
              className="lapchart__line" />

        {clips.map((clip) => {
          if (clip.lap_number == null) return null
          const lap = laps.find((l) => l.lap_number === clip.lap_number)
          const quadrant = QUADRANT[clip.label] ?? QUADRANT.UNCERTAIN
          const cy = lap?.lap_duration != null ? y(lap.lap_duration) : PAD_T + 14
          const selected = clip.clip_id === selectedId
          return (
            <g key={clip.clip_id} className="lapchart__marker">
              <line x1={x(clip.lap_number)} y1={PAD_T} x2={x(clip.lap_number)} y2={H - PAD_B}
                    stroke={quadrant.color} strokeWidth={selected ? 2 : 1}
                    opacity={selected ? 0.85 : 0.35} />
              <circle cx={x(clip.lap_number)} cy={cy} r={selected ? 7 : 5}
                      fill={quadrant.color} stroke="var(--bg)" strokeWidth="2"
                      tabIndex={0} role="button"
                      aria-label={`Lap ${clip.lap_number}, ${clip.label}`}
                      onClick={() => onSelect?.(clip.clip_id)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault()
                          onSelect?.(clip.clip_id)
                        }
                      }} />
            </g>
          )
        })}

        {stints.map((stint, i) => {
          const compound = COMPOUND[(stint.compound ?? '').toUpperCase()]
          if (!compound) return null
          return (
            <g key={i}>
              <rect x={x(stint.start)} y={H - PAD_B + 8}
                    width={Math.max(2, x(stint.end) - x(stint.start))} height={6}
                    fill={compound.color} rx="1" />
              <text x={x(stint.start) + 3} y={H + 26} className="lapchart__compound num"
                    fill={compound.color}>
                {compound.letter}
              </text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}
