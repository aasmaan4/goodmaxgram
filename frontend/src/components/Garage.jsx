import { isReadable, quadrantOf, labelText } from '../lib/format'

/**
 * Every driver in this race, ranked by how much attention each is asking for.
 *
 * The single-driver dashboard routes attention between MOMENTS. A performance director
 * covers a garage and a race director covers a field, and for them the first question is
 * which PERSON to look at — a harder and more valuable version of the same problem.
 *
 * Only drivers from the same session appear. That is the point: same laps, same weather,
 * same circuit, so a difference between two rows is a difference between two people
 * rather than between two Sundays.
 *
 * Ranked by flagged count, then by how far the strongest reading sits from that driver's
 * own normal. A driver with no flagged calls is still listed — "nothing here needs you"
 * is an answer, and hiding the quiet rows would turn a triage list into a highlight reel.
 */

const isFlagged = (label) => label !== 'CALM' && isReadable(label)

export default function Garage({ clips = [], activeKey, onChoose, sessionKeyOf }) {
  const active = clips.find((c) => sessionKeyOf(c.identity) === activeKey)
  const raceId = active?.identity?.race_id
  if (!raceId) return null

  const byDriver = new Map()
  for (const clip of clips) {
    if (clip.identity.race_id !== raceId) continue
    const key = sessionKeyOf(clip.identity)
    if (!byDriver.has(key)) {
      byDriver.set(key, {
        key,
        acronym: clip.identity.driver_acronym ?? clip.identity.driver_id,
        name: clip.identity.driver_full_name,
        team: clip.identity.team_name,
        clips: [],
      })
    }
    byDriver.get(key).clips.push(clip)
  }

  const rows = [...byDriver.values()]
    .map((row) => {
      const flagged = row.clips.filter((c) => isFlagged(c.fusion.label))
      const peak = Math.max(...row.clips.map((c) => Math.abs(c.fusion.arousal)), 0)
      return { ...row, flagged: flagged.length, peak }
    })
    .sort((a, b) => b.flagged - a.flagged || b.peak - a.peak)

  // A single driver is not a garage; the panel only earns its place with a field.
  if (rows.length < 2) return null

  const widest = Math.max(...rows.map((r) => r.clips.length), 1)

  return (
    <div className="garage">
      <ol className="garage__list">
        {rows.map((row) => {
          const selected = row.key === activeKey
          return (
            <li key={row.key}>
              <button
                type="button"
                className={`garage__row${selected ? ' is-selected' : ''}`}
                onClick={() => onChoose(row.key)}
                aria-current={selected ? 'true' : undefined}
              >
                <span className="garage__driver num">{row.acronym}</span>

                {/* One cell per call, coloured by its reading. Denser than a sparkline
                    and it survives a driver with three clips, which a line chart does not. */}
                <span className="garage__strip" style={{ '--cells': widest }}>
                  {row.clips
                    .slice()
                    .sort((a, b) =>
                      (a.identity.lap_number ?? 0) - (b.identity.lap_number ?? 0))
                    .map((clip) => (
                      <i
                        key={clip.identity.clip_id}
                        className="garage__cell"
                        style={{ background: (quadrantOf(clip.fusion.label)).color }}
                        title={`Lap ${clip.identity.lap_number ?? '—'} · ${labelText(clip.fusion.label)}`}
                      />
                    ))}
                </span>

                <span className="garage__count num">
                  {row.flagged > 0
                    ? <><strong>{row.flagged}</strong> of {row.clips.length}</>
                    : <span className="muted">0 of {row.clips.length}</span>}
                </span>
              </button>
            </li>
          )
        })}
      </ol>

      <p className="garage__note muted">
        Same session for every row — same laps, same weather, same circuit — so a
        difference here is a difference between drivers, not between races. Ranked by calls
        worth a listen. A driver with none still appears: “nothing here needs you” is an
        answer, and dropping the quiet rows would make this a highlight reel instead of a
        triage list.
      </p>
    </div>
  )
}
