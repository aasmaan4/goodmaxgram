import { useEffect, useMemo, useRef, useState } from 'react'
import { flagOf, splitGP, teamColor } from '../lib/f1'
import { Headshot } from './SessionPicker'

/**
 * The driver/race picker as an overlay, not a dropdown. Issue: a `<select>`-shaped list
 * answers "which of these am I" after you've already read every row; a screen you choose
 * a face FROM, the way a fighting game picks a character, answers it before you've read
 * anything. Same data as the old racepick menu (SessionPicker.jsx) — grouped
 * driver-weekends — laid out as a race strip you pick first and a driver grid you pick
 * second, because "same laps, same weather, same circuit" is the frame the rest of the
 * dashboard already insists on (see SessionPicker's own note on this).
 *
 * Selecting a card holds on `.is-selecting` for one `--d-mid` beat before calling
 * onChoose/onClose — long enough to read as a choice landing, short enough that it never
 * reads as latency.
 */
export default function DriverSelect({ sessions = [], currentKey, onChoose, onClose }) {
  const panelRef = useRef(null)
  const [selectingKey, setSelectingKey] = useState(null)

  const races = useMemo(() => {
    const byGp = []
    for (const s of sessions) {
      let group = byGp.find((r) => r.gp === s.grandPrix)
      if (!group) byGp.push((group = { gp: s.grandPrix, rows: [] }))
      group.rows.push(s)
    }
    // A hue per race, rotated deterministically off its position in the list rather than
    // hashed off the name — adjacent races then land visually apart instead of risking a
    // near-repeat hue from a hash collision. Kept out of the quadrant ramp and off the
    // team-livery hues on purpose (DESIGN.md: colour is protocol, never doubled up).
    return byGp.map((r, i) => ({ ...r, color: `oklch(0.72 0.16 ${(140 + i * 53) % 360})` }))
  }, [sessions])

  const [activeRace, setActiveRace] = useState(() => {
    const current = sessions.find((s) => s.key === currentKey)
    return current?.grandPrix ?? races[0]?.gp ?? null
  })

  useEffect(() => {
    const onKey = (event) => { if (event.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const race = races.find((r) => r.gp === activeRace) ?? races[0]
  if (!race) return null
  const gp = splitGP(race.gp)

  const pick = (key) => {
    if (selectingKey) return
    setSelectingKey(key)
    window.setTimeout(() => { onChoose(key); onClose() }, 420)
  }

  return (
    <div className="driverselect" role="dialog" aria-modal="true" aria-label="Choose driver and race"
         onPointerDown={(e) => { if (!panelRef.current?.contains(e.target)) onClose() }}>
      <div className="driverselect__panel" ref={panelRef} style={{ '--race': race.color }}>
        <div className="driverselect__head">
          <div>
            <p className="driverselect__eyebrow muted">Choose a driver</p>
            <h2 className="driverselect__title">
              <span aria-hidden="true">{flagOf(race.gp)}</span> {gp.name}
              <span className="driverselect__year num">{gp.year}</span>
            </h2>
          </div>
          <button type="button" className="driverselect__close" onClick={onClose} aria-label="Close">
            <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
              <path d="M2 2l12 12M14 2L2 14" fill="none" stroke="currentColor" strokeWidth="1.6" />
            </svg>
          </button>
        </div>

        {/* The race strip. Each segment carries its own hue so picking a race feels like
            picking a position on a season timeline, not opening a second dropdown. */}
        <div className="driverselect__races" role="tablist" aria-label="Race weekend">
          {races.map((r) => {
            const parts = splitGP(r.gp)
            return (
              <button
                key={r.gp}
                type="button"
                role="tab"
                aria-selected={r.gp === activeRace}
                className={`driverselect__racechip${r.gp === activeRace ? ' is-active' : ''}`}
                style={{ '--race': r.color }}
                onClick={() => setActiveRace(r.gp)}
              >
                <span aria-hidden="true">{flagOf(r.gp)}</span>
                <span className="driverselect__racechip-label">{parts.year} {parts.name}</span>
                <span className="driverselect__racechip-count num">{r.rows.length}</span>
              </button>
            )
          })}
        </div>

        <div className="driverselect__grid">
          {race.rows.map((row) => (
            <button
              key={row.key}
              type="button"
              className={`driverselect__card${row.key === currentKey ? ' is-current' : ''}${selectingKey === row.key ? ' is-selecting' : ''}${selectingKey && selectingKey !== row.key ? ' is-fading' : ''}`}
              style={{ '--team': teamColor(row.team) }}
              onClick={() => pick(row.key)}
            >
              {row.flagged > 0 && <span className="driverselect__flagged num">{row.flagged}</span>}
              <Headshot src={row.headshot} acronym={row.acronym} className="shot--xl" />
              <span className="driverselect__acr">{row.acronym}</span>
              <span className="driverselect__name">{row.name}</span>
              <span className="driverselect__team">{row.team ?? '—'}</span>
              <span className="driverselect__count muted num">{row.count} calls</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}
