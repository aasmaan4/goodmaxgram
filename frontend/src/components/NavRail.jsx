import { Headshot } from './SessionPicker'
import { isReadable, quadrantOf, labelText } from '../lib/format'
import { teamColor } from '../lib/f1'
import { go, ROUTE } from '../lib/route'

/**
 * The persistent left rail.
 *
 * Navigation used to live only in the top bar, competing for width with the session
 * identity, the source pill and four mode toggles — so the three ROUTES read as peers of
 * "Demo mode", and the keyboard shortcuts had nowhere permanent to be shown. A rail gives
 * routes, the attention list and the shortcuts a fixed home, which is what lets the main
 * column tighten up: it no longer has to carry chrome as well as content.
 *
 * The attention list is the same ranking the Alerts panel uses — most extreme reading
 * first — deliberately, not a second opinion about what matters.
 */

const TOOLS = [
  { key: 'D', name: 'Demo scale' },
  { key: 'B', name: 'Blind pit wall' },
  { key: 'S', name: 'Guided tour' },
  { key: 'R', name: 'Replay session' },
]

export default function NavRail({ identity, active, clips = [], selectedId, onSelect, onOpenPicker }) {
  const ranked = [...clips]
    .sort((a, b) => Math.abs(b.arousal ?? 0) - Math.abs(a.arousal ?? 0))
    .slice(0, 6)
  const flagged = clips.filter((c) => c.label !== 'CALM' && isReadable(c.label)).length

  return (
    <aside className="rail" style={{ '--team': teamColor(identity?.team_name) }}>
      {/* The nameplate. A broadcast tower leads with the car number and the three-letter
          code because that is what a viewer tracks, so those carry the weight here and the
          full name sits under them. The whole plate is the way back to the picker. */}
      <button type="button" className="rail__plate" onClick={onOpenPicker} title="Change driver">
        <span className="rail__platetop">
          <i className="rail__num num">{identity?.driver_number ?? '—'}</i>
          <Headshot src={identity?.headshot_url} acronym={identity?.driver_acronym} className="shot--lg" />
        </span>
        <span className="rail__acr">{identity?.driver_acronym ?? '—'}</span>
        <span className="rail__name">{identity?.driver_full_name ?? identity?.driver_id ?? '—'}</span>
        <span className="rail__team">{identity?.team_name ?? '—'}</span>
        <span className="rail__swap">Change driver</span>
      </button>

      <nav className="rail__nav">
        <RailLink route={ROUTE.HOME} active={active} label="Dashboard" note="evidence for one moment" />
        <RailLink route={ROUTE.RACE} active={active} label="Race" note="the whole grid, live" />
        <RailLink route={ROUTE.METHODOLOGY} active={active} label="Methodology" note="the model, in full" />
      </nav>

      {ranked.length > 0 && (
        <div className="rail__section">
          <p className="rail__head">
            <span>Attention</span>
            <span className="num">{flagged} of {clips.length}</span>
          </p>
          <ul className="rail__alerts">
            {ranked.map((clip) => {
              const quadrant = quadrantOf(clip.label)
              return (
                <li key={clip.clip_id}>
                  <button
                    type="button"
                    className={`rail__alert${clip.clip_id === selectedId ? ' is-selected' : ''}`}
                    onClick={() => onSelect?.(clip.clip_id)}
                  >
                    <span className="rail__lap num">{clip.lap_number ? `L${clip.lap_number}` : '—'}</span>
                    <span className="rail__label num" style={{ color: quadrant.color }}>{labelText(clip.label)}</span>
                    <span className="rail__z num">{(clip.arousal ?? 0) >= 0 ? '+' : ''}{Number(clip.arousal ?? 0).toFixed(2)}</span>
                  </button>
                </li>
              )
            })}
          </ul>
        </div>
      )}

      <div className="rail__tools">
        {TOOLS.map((tool) => (
          <span key={tool.key} className="rail__tool">
            <kbd>{tool.key}</kbd>{tool.name}
          </span>
        ))}
      </div>
    </aside>
  )
}

function RailLink({ route, active, label, note }) {
  const isOn = active === route
  return (
    <a
      className={`rail__link${isOn ? ' is-on' : ''}`}
      href={`#/${route}`}
      aria-current={isOn ? 'page' : undefined}
      onClick={(event) => { event.preventDefault(); go(route) }}
    >
      <b>{label}</b>
      <span className="muted">{note}</span>
    </a>
  )
}
