import { useMemo } from 'react'
import { quadrantOf, labelText } from '../lib/format'
import { makeProjection } from '../lib/track'

/**
 * Where on the circuit each radio call happened.
 *
 * TWO SOURCES, IN ORDER OF HONESTY. When the race has a traced circuit
 * (`scripts/20_build_circuit.py` — one real lap of continuous position data, already in
 * time order) it is drawn straight through: the samples ARE the racing line, so there is
 * nothing to infer. Only when that is missing does this fall back to the per-clip position
 * cloud, which `04_ingest_context.py` stores sorted by coordinate rather than by time and
 * therefore has to be walked nearest-neighbour first. That walk is a guess — it cuts
 * corners where two straights run close together — so it is the fallback, not the default.
 *
 * Calls are NUMBERED, in the order they were said. A colour alone said what a call read
 * as but not when it happened, which left the map unable to answer the question the panel
 * is for: what was going on, and in what order.
 *
 * The world -> SVG transform comes from lib/track.js, because the Race Simulation draws
 * cars on this same circuit and the two must agree exactly.
 */

const PAD = 46
const W = 620
const GAP_FACTOR = 4

export function traceOutline(outline) {
  if (outline.length < 2) return []
  const pts = outline.map(([x, y]) => ({ x, y }))
  const remaining = pts.slice(1)
  const ordered = [pts[0]]
  const steps = []

  let current = pts[0]
  while (remaining.length) {
    let bestIdx = 0
    let bestDist = Infinity
    for (let i = 0; i < remaining.length; i++) {
      const dx = remaining[i].x - current.x
      const dy = remaining[i].y - current.y
      const d = dx * dx + dy * dy
      if (d < bestDist) { bestDist = d; bestIdx = i }
    }
    current = remaining[bestIdx]
    remaining.splice(bestIdx, 1)
    ordered.push(current)
    steps.push(Math.sqrt(bestDist))
  }

  const sorted = [...steps].sort((a, b) => a - b)
  const median = sorted[Math.floor(sorted.length / 2)] || 1
  const gapAt = new Set()
  steps.forEach((step, i) => { if (step > median * GAP_FACTOR) gapAt.add(i + 1) })
  return ordered.map((p, i) => ({ ...p, breakBefore: gapAt.has(i) }))
}

const colorByQuadrant = (clip) => (quadrantOf(clip.label)).color
const titleByQuadrant = (clip) => `Lap ${clip.lap_number ?? '—'} · ${labelText(clip.label)}`

export default function TrackMap({
  outline = [], circuit = null, clips = [], selectedId, onSelect, live = false,
  colorOf = colorByQuadrant, titleOf = titleByQuadrant,
}) {
  // The traced lap when there is one, else the walked cloud.
  const traced = useMemo(() => {
    if (circuit?.length) return circuit.map(([x, y]) => ({ x, y, breakBefore: false }))
    return traceOutline(outline)
  }, [circuit, outline])

  const projection = useMemo(() => {
    const points = traced.length
      ? traced
      : clips.filter((c) => c.track_position).map((c) => c.track_position)
    return makeProjection(points, W, PAD)
  }, [traced, clips])

  // Numbered in the order the calls were made, so the map reads as a sequence.
  const placed = useMemo(() => {
    const withPos = clips.filter((c) => c.track_position)
    return withPos.map((clip, i) => ({ ...clip, ordinal: i + 1 }))
  }, [clips])

  if (!projection) {
    return (
      <p className="muted trackmap__empty">
        No position data for this session. The circuit is drawn from OpenF1{' '}
        <code>location</code> samples; a session without them shows no map rather than a
        generic outline.
      </p>
    )
  }

  const { H, px, py } = projection

  const d = traced
    .map((p, i) => `${i === 0 || p.breakBefore ? 'M' : 'L'}${px(p.x).toFixed(1)} ${py(p.y).toFixed(1)}`)
    .join('') + (circuit?.length ? 'Z' : '')

  // Start/finish, and the direction of travel one segment along it. Only meaningful on a
  // traced lap — the walked cloud has no true beginning.
  const start = circuit?.length ? traced[0] : null
  const next = circuit?.length ? traced[Math.min(6, traced.length - 1)] : null
  const angle = start && next
    ? (Math.atan2(py(next.y) - py(start.y), px(next.x) - px(start.x)) * 180) / Math.PI
    : 0

  return (
    <div className="trackmap">
      <svg viewBox={`0 0 ${W} ${H}`} className="trackmap__svg" role="img"
           aria-label={`Circuit map showing where ${placed.length} radio calls happened`}>
        {traced.length > 0 && (
          <>
            <path d={d} className="trackmap__bed" strokeLinecap="round" strokeLinejoin="round" fill="none" />
            <path d={d} className="trackmap__track" strokeLinecap="round" strokeLinejoin="round" fill="none" />
          </>
        )}

        {start && (
          <g transform={`translate(${px(start.x)} ${py(start.y)}) rotate(${angle})`}>
            <rect x="-3" y="-17" width="6" height="34" className="trackmap__startline" />
            {/* Counter-rotated so the word stays horizontal whatever direction the start
                straight runs — a label that reads upside down on half the circuits is worse
                than no label. */}
            <text x="0" y="-26" className="trackmap__startlabel" textAnchor="middle"
                  transform={`rotate(${-angle})`}>START</text>
          </g>
        )}

        {placed.map((clip) => {
          const isSelected = clip.clip_id === selectedId
          const color = colorOf(clip)
          const cx = px(clip.track_position.x)
          const cy = py(clip.track_position.y)
          return (
            <g key={clip.clip_id} className="trackmap__call"
               onClick={() => onSelect?.(clip.clip_id)}
               tabIndex={0}
               role="button"
               aria-label={titleOf(clip)}
               onKeyDown={(e) => {
                 if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelect?.(clip.clip_id) }
               }}>
              {isSelected && (
                <circle cx={cx} cy={cy} r="22" className={`trackmap__halo${live ? ' is-live' : ''}`} />
              )}
              <circle cx={cx} cy={cy} r={isSelected ? 17 : 13}
                      fill={color} style={{ color }}
                      className={`trackmap__dot${isSelected ? ' is-selected' : ''}`} />
              <text x={cx} y={cy + 4.6} className="trackmap__ord" textAnchor="middle">
                {clip.ordinal}
              </text>
              <title>{`${clip.ordinal}. ${titleOf(clip)}`}</title>
            </g>
          )
        })}
      </svg>

      <p className="trackmap__note muted">
        {circuit?.length
          ? <>Circuit traced from one real lap of OpenF1 position data, in the order it was
             driven. Calls are numbered as they were said.</>
          : <>Circuit pooled from the position windows around each call — an outline, not a
             lap, so its running order is inferred.</>}
        {' '}{placed.length} of {clips.length} calls have a position; grid and post-race
        radio sits outside the timed session.
      </p>
    </div>
  )
}
