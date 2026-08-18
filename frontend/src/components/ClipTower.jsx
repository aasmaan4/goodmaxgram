import { clockUTC, num, quadrantOf, labelText } from '../lib/format'

/**
 * The timing tower: every scored clip, ranked, always visible.
 *
 * Borrowed straight from F1 live timing because it is the right affordance — a dense
 * ranked list you scan rather than navigate. Sorted by |arousal| so the moments worth
 * listening to are at the top, which is the entire product proposition.
 */
export default function ClipTower({ clips = [], selectedId, onSelect }) {
  const ranked = [...clips].sort((a, b) => Math.abs(b.arousal) - Math.abs(a.arousal))

  return (
    <ol className="tower" role="listbox" aria-label="Scored clips, ranked by deviation">
      {ranked.map((clip, i) => {
        const quadrant = quadrantOf(clip.label)
        const selected = clip.clip_id === selectedId
        return (
          <li key={clip.clip_id}>
            <button
              type="button"
              role="option"
              aria-selected={selected}
              className={`tower__row${selected ? ' is-selected' : ''}`}
              style={{ '--q': quadrant.color }}
              onClick={() => onSelect(clip.clip_id)}
            >
              <span className="tower__pos num">{i + 1}</span>
              <span className="tower__lap num">
                {clip.lap_number == null ? '—' : `L${clip.lap_number}`}
              </span>
              <span className="tower__label">{labelText(clip.label)}</span>
              <span className="tower__bar" aria-hidden="true">
                <span
                  className="tower__bar-fill"
                  style={{ width: `${Math.min(100, (Math.abs(clip.arousal) / 2) * 100)}%` }}
                />
              </span>
              <span className="tower__arousal num">
                {clip.arousal >= 0 ? '+' : ''}
                {num(clip.arousal, 2)}
              </span>
              <span className="tower__clock num muted">{clockUTC(clip.message_timestamp_utc)}</span>
            </button>
          </li>
        )
      })}
    </ol>
  )
}
