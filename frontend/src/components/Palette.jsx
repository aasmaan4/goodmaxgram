import { labelText } from '../lib/format'
import { useEffect, useMemo, useRef, useState } from 'react'
import { ROUTE, go } from '../lib/route'

/**
 * Cmd-K. One filtered list over data the app already has.
 *
 * No dependency and no fuzzy-match library: a case-insensitive substring over a few
 * hundred rows is instant, and a wrong fuzzy hit on a keyboard-driven instrument is worse
 * than no match. It also solves a real problem — the app has eight single-key shortcuts
 * and, before this, nowhere that listed them.
 */
export default function Palette({
  open,
  onClose,
  sessions = [],
  clips = [],
  onChooseSession,
  onSelect,
}) {
  const [query, setQuery] = useState('')
  const [cursor, setCursor] = useState(0)
  const inputRef = useRef(null)

  useEffect(() => {
    if (open) {
      setQuery('')
      setCursor(0)
      inputRef.current?.focus()
    }
  }, [open])

  const items = useMemo(() => {
    const rows = [
      { kind: 'Mode', label: 'Dashboard', run: () => go(ROUTE.HOME) },
      { kind: 'Mode', label: 'Race simulation', run: () => go(ROUTE.RACE) },
      { kind: 'Mode', label: 'Methodology', run: () => go(ROUTE.METHODOLOGY) },
      ...sessions.map((s) => ({
        kind: 'Session',
        label: `${s.acronym} · ${s.grandPrix}`,
        meta: `${s.flagged} flagged of ${s.count}`,
        run: () => onChooseSession(s.key),
      })),
      ...clips.map((c) => ({
        kind: 'Moment',
        label: `Lap ${c.lap_number ?? '—'} · ${labelText(c.label)}`,
        meta: c.arousal == null ? '—' : c.arousal.toFixed(2),
        run: () => onSelect(c.clip_id),
      })),
    ]
    const q = query.trim().toLowerCase()
    if (!q) return rows.slice(0, 40)
    return rows
      .filter((r) => `${r.kind} ${r.label} ${r.meta ?? ''}`.toLowerCase().includes(q))
      .slice(0, 40)
  }, [query, sessions, clips, onChooseSession, onSelect])

  if (!open) return null

  const run = (item) => {
    item.run()
    onClose()
  }

  return (
    <div className="palette__backdrop" onClick={onClose} role="presentation">
      <div
        className="palette"
        role="dialog"
        aria-modal="true"
        aria-label="Command palette"
        onClick={(e) => e.stopPropagation()}
      >
        <input
          ref={inputRef}
          className="palette__input"
          value={query}
          placeholder="Jump to a session, a moment, or a mode…"
          onChange={(e) => {
            setQuery(e.target.value)
            setCursor(0)
          }}
          onKeyDown={(e) => {
            if (e.key === 'Escape') return onClose()
            if (e.key === 'ArrowDown') {
              e.preventDefault()
              setCursor((c) => Math.min(c + 1, items.length - 1))
            }
            if (e.key === 'ArrowUp') {
              e.preventDefault()
              setCursor((c) => Math.max(c - 1, 0))
            }
            if (e.key === 'Enter' && items[cursor]) {
              e.preventDefault()
              run(items[cursor])
            }
          }}
        />
        <ol className="palette__list">
          {items.length === 0 && <li className="palette__none muted">Nothing matches.</li>}
          {items.map((item, i) => (
            <li key={`${item.kind}-${item.label}-${i}`}>
              <button
                type="button"
                className={`palette__row${i === cursor ? ' is-cursor' : ''}`}
                onMouseEnter={() => setCursor(i)}
                onClick={() => run(item)}
              >
                <span className="palette__kind num muted">{item.kind}</span>
                <span className="palette__label">{item.label}</span>
                {item.meta && <span className="palette__meta num muted">{item.meta}</span>}
              </button>
            </li>
          ))}
        </ol>
      </div>
    </div>
  )
}
