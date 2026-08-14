import { useMemo } from 'react'
import { QUADRANT } from '../lib/format'

/**
 * Where on the circuit each radio call happened.
 *
 * Every point here is a real OpenF1 `location` sample — the outline is pooled from the
 * same position windows the clips already needed, so the map is drawn from the data
 * rather than from a stored circuit graphic. That matters for a project whose stated
 * anti-reference is a fake-telemetry aesthetic: there is no SVG of Hungaroring in this
 * repo, and if the corpus moves to another circuit this map follows it for free.
 *
 * The outline is ONE path element, not 1329 circles. Each point becomes a zero-length
 * subpath (`M x y h 0.01`) and `stroke-linecap: round` renders it as a dot, which keeps
 * the whole track to a single DOM node.
 */

// OpenF1 reports position in tenths of a metre, y increasing north. SVG y increases
// downward, so the vertical axis is flipped on the way in.
const PAD = 40

export default function TrackMap({ outline = [], clips = [], selectedId, onSelect }) {
  const view = useMemo(() => {
    const points = outline.length ? outline : clips.filter((c) => c.track_position)
      .map((c) => [c.track_position.x, c.track_position.y])
    if (!points.length) return null
    const xs = points.map((p) => (Array.isArray(p) ? p[0] : p.x))
    const ys = points.map((p) => (Array.isArray(p) ? p[1] : p.y))
    const x0 = Math.min(...xs), x1 = Math.max(...xs)
    const y0 = Math.min(...ys), y1 = Math.max(...ys)
    return { x0, x1, y0, y1, w: x1 - x0 || 1, h: y1 - y0 || 1 }
  }, [outline, clips])

  if (!view) {
    return (
      <p className="muted trackmap__empty">
        No position data for this session. The circuit is drawn from OpenF1{' '}
        <code>location</code> samples taken around each radio call; a session without them
        shows no map rather than a generic outline.
      </p>
    )
  }

  const W = 600
  const H = Math.round((W * view.h) / view.w)
  const px = (x) => PAD + ((x - view.x0) / view.w) * (W - PAD * 2)
  const py = (y) => PAD + ((view.y1 - y) / view.h) * (H - PAD * 2)

  const track = outline.map(([x, y]) => `M${px(x).toFixed(1)} ${py(y).toFixed(1)}h.01`).join('')
  const placed = clips.filter((c) => c.track_position)

  return (
    <div className="trackmap">
      <svg viewBox={`0 0 ${W} ${H}`} className="trackmap__svg" role="img"
           aria-label={`Circuit map showing where ${placed.length} radio calls happened`}>
        {/* Drawn twice: a wide dark bed and a narrower light line over it. The single
            dotted stroke read as a scattering of grey specks in a large empty panel —
            two passes turn the same 1,329 samples into something that reads as asphalt,
            without inventing a circuit graphic or changing what the dots are. */}
        {outline.length > 0 && (
          <>
            <path d={track} className="trackmap__bed" strokeLinecap="round" fill="none" />
            <path d={track} className="trackmap__track" strokeLinecap="round" fill="none" />
          </>
        )}

        {placed.map((clip) => {
          const isSelected = clip.clip_id === selectedId
          const quadrant = QUADRANT[clip.label] ?? QUADRANT.UNCERTAIN
          return (
            <g key={clip.clip_id} className="trackmap__call">
              {isSelected && (
                <circle cx={px(clip.track_position.x)} cy={py(clip.track_position.y)} r="11"
                        className="trackmap__halo" />
              )}
              <circle
                cx={px(clip.track_position.x)}
                cy={py(clip.track_position.y)}
                r={isSelected ? 6 : 4}
                fill={quadrant.color}
                className={`trackmap__dot${isSelected ? ' is-selected' : ''}`}
                onClick={() => onSelect?.(clip.clip_id)}
                tabIndex={0}
                role="button"
                aria-label={`Lap ${clip.lap_number ?? '—'}, ${clip.label}`}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault()
                    onSelect?.(clip.clip_id)
                  }
                }}
              >
                <title>Lap {clip.lap_number ?? '—'} · {clip.label}</title>
              </circle>
            </g>
          )
        })}
      </svg>

      <p className="trackmap__note muted">
        Circuit traced from {outline.length.toLocaleString()} OpenF1 position samples, pooled
        from the windows around each call. {placed.length} of {clips.length} calls have a
        position — grid and post-race radio sits outside the timed session.
      </p>
    </div>
  )
}
