import { quadrantOf, labelText } from '../lib/format'

/**
 * Arousal x valence plane. The two-axis model IS the differentiator, so it gets a real
 * plot rather than a badge — you can see that FATIGUED occupies a quadrant a categorical
 * model has no class for.
 *
 * Position doubles as the non-colour channel for quadrant identity (PRODUCT.md
 * accessibility: colour is never the only signal).
 */

const PAD = 34
const SIZE = 300

export default function Scatter({ clips = [], selectedId, onSelect }) {
  const toX = (valence) => PAD + ((Math.max(-1, Math.min(1, valence)) + 1) / 2) * (SIZE - PAD * 2)
  const toY = (arousal) => {
    const clamped = Math.max(-2.5, Math.min(2.5, arousal))
    return SIZE - PAD - ((clamped + 2.5) / 5) * (SIZE - PAD * 2)
  }

  return (
    <div className="scatter">
      <svg viewBox={`0 0 ${SIZE} ${SIZE}`} className="scatter__svg" role="img"
           aria-label="Arousal against valence for every scored clip">
        <rect x={PAD} y={PAD} width={SIZE - PAD * 2} height={(SIZE - PAD * 2) / 2}
              fill="var(--q-stressed)" opacity="0.05" />
        <rect x={SIZE / 2} y={PAD} width={(SIZE - PAD * 2) / 2} height={(SIZE - PAD * 2) / 2}
              fill="var(--q-energised)" opacity="0.07" />
        <rect x={PAD} y={SIZE / 2} width={(SIZE - PAD * 2) / 2} height={(SIZE - PAD * 2) / 2}
              fill="var(--q-fatigued)" opacity="0.07" />
        <rect x={SIZE / 2} y={SIZE / 2} width={(SIZE - PAD * 2) / 2} height={(SIZE - PAD * 2) / 2}
              fill="var(--q-calm)" opacity="0.05" />

        <line x1={SIZE / 2} y1={PAD} x2={SIZE / 2} y2={SIZE - PAD}
              stroke="var(--line-bright)" strokeWidth="1" />
        <line x1={PAD} y1={SIZE / 2} x2={SIZE - PAD} y2={SIZE / 2}
              stroke="var(--line-bright)" strokeWidth="1" />

        <text x={SIZE - PAD} y={PAD - 10} className="scatter__q" textAnchor="end"
              fill="var(--q-energised)">ENERGISED</text>
        <text x={PAD} y={PAD - 10} className="scatter__q" fill="var(--q-stressed)">STRESSED</text>
        <text x={PAD} y={SIZE - PAD + 18} className="scatter__q"
              fill="var(--q-fatigued)">FATIGUED</text>
        <text x={SIZE - PAD} y={SIZE - PAD + 18} className="scatter__q" textAnchor="end"
              fill="var(--q-calm)">CALM</text>

        <text x={SIZE / 2} y={SIZE - 6} className="scatter__ax" textAnchor="middle">
          valence →
        </text>
        <text x={10} y={SIZE / 2} className="scatter__ax" textAnchor="middle"
              transform={`rotate(-90 10 ${SIZE / 2})`}>
          arousal →
        </text>

        {clips.map((clip, i) => {
          const selected = clip.clip_id === selectedId
          const quadrant = quadrantOf(clip.label)
          return (
            <g key={clip.clip_id}>
              {/* Uncertainty on the arousal axis only. Valence is not z-scored against a
                  resampled baseline (Fix 2), so it has no interval of this kind and
                  drawing one would invent symmetry the model does not have. */}
              {clip.arousal_ci && (
                <line
                  x1={toX(clip.valence)} x2={toX(clip.valence)}
                  y1={toY(clip.arousal_ci.high)} y2={toY(clip.arousal_ci.low)}
                  stroke={quadrant.color}
                  strokeOpacity={selected ? 0.85 : 0.3}
                  strokeWidth={selected ? 2 : 1.25}
                  strokeLinecap="round"
                  className="scatter__ci"
                />
              )}
              <circle
                cx={toX(clip.valence)}
                cy={toY(clip.arousal)}
                r={selected ? 9 : 5.5}
                fill={quadrant.color}
                fillOpacity={selected ? 1 : 0.55}
                stroke={selected ? 'var(--ink)' : 'transparent'}
                strokeWidth="2"
                className="scatter__dot"
                style={{ '--delay': `${i * 45}ms` }}
                tabIndex={0}
                role="button"
                aria-label={`Lap ${clip.lap_number ?? 'unknown'}, ${labelText(clip.label)}`}
                onClick={() => onSelect?.(clip.clip_id)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault()
                    onSelect?.(clip.clip_id)
                  }
                }}
              />
              {selected && (
                <circle cx={toX(clip.valence)} cy={toY(clip.arousal)} r={9}
                        fill="none" stroke={quadrant.color} strokeWidth="2"
                        className="scatter__pulse" />
              )}
            </g>
          )
        })}
      </svg>

      <p className="scatter__note muted">
        Arousal is z-scored against this driver's own baseline. Valence deliberately is not —
        z-scoring it would make 0 mean "typical for this driver" rather than "neutral", and
        the quadrants would stop meaning anything.
      </p>
    </div>
  )
}
