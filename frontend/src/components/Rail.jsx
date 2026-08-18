import { isReadable } from '../lib/format'
import ClipTower from './ClipTower'
import { ROUTE, go } from '../lib/route'

/**
 * The persistent left rail.
 *
 * The attention queue used to render two-thirds of the way down a fourteen-panel scroll,
 * which put the single sentence this product exists to say — "these are the moments worth
 * your attention" — below the fold. It is the first thing in the rail now, and it stays on
 * screen while the stage changes underneath it.
 *
 * Modes are routes rather than toggles because Race Simulation cannot live inside a
 * scroll; it needs the whole stage. Making it a route also means it is a link.
 */

const MODES = [
  { route: ROUTE.HOME, label: 'Dashboard', hint: 'evidence for one moment' },
  { route: ROUTE.RACE, label: 'Race', hint: 'the whole grid, live' },
  { route: ROUTE.METHODOLOGY, label: 'Methodology', hint: 'the model, in full' },
]

export default function Rail({
  route,
  clips = [],
  selectedId,
  onSelect,
  demo,
  onToggleDemo,
  blind,
  onToggleBlind,
  story,
  onToggleStory,
  replay,
  onOpenPalette,
}) {
  const flagged = clips.filter((c) => c.label !== 'CALM' && isReadable(c.label)).length

  return (
    <aside className="rail" aria-label="Navigation and attention queue">
      <nav className="rail__modes" aria-label="Mode">
        {MODES.map((mode) => (
          <button
            key={mode.label}
            type="button"
            className={`rail__mode${route === mode.route ? ' is-on' : ''}`}
            aria-current={route === mode.route ? 'page' : undefined}
            onClick={() => go(mode.route)}
          >
            <span className="rail__mode-label">{mode.label}</span>
            <span className="rail__mode-hint muted">{mode.hint}</span>
          </button>
        ))}
      </nav>

      {route !== ROUTE.METHODOLOGY && (
        <section className="rail__section" aria-labelledby="rail-attention">
          <h2 id="rail-attention" className="rail__heading">
            Attention
            <span className="rail__count num">
              {flagged} of {clips.length}
            </span>
          </h2>
          {clips.length === 0 ? (
            <p className="muted rail__empty">No radio yet.</p>
          ) : (
            <ClipTower clips={clips} selectedId={selectedId} onSelect={onSelect} />
          )}
        </section>
      )}

      <section className="rail__section rail__controls" aria-label="Modes and shortcuts">
        <RailToggle k="D" label="Demo scale" on={demo} onClick={onToggleDemo} />
        <RailToggle k="B" label="Blind pit wall" on={blind} onClick={onToggleBlind} />
        <RailToggle k="S" label="Guided tour" on={story} onClick={onToggleStory} />
        {replay?.available && (
          <RailToggle
            k="R"
            label="Replay session"
            on={replay.active}
            onClick={() => (replay.active ? replay.exit() : replay.enter())}
          />
        )}
        <button type="button" className="rail__toggle" onClick={onOpenPalette}>
          <kbd className="rail__key">⌘K</kbd>
          <span>Everything</span>
        </button>
      </section>
    </aside>
  )
}

function RailToggle({ k, label, on, onClick }) {
  return (
    <button
      type="button"
      className={`rail__toggle${on ? ' is-on' : ''}`}
      aria-pressed={on}
      onClick={onClick}
    >
      <kbd className="rail__key">{k}</kbd>
      <span>{label}</span>
    </button>
  )
}
