import { useEffect, useRef, useState } from 'react'
import { flagOf, splitGP, teamColor } from '../lib/f1'
import { API_BASE } from '../api'

/**
 * Driver-weekend picker.
 *
 * A native <select> used to do this job, and it was the right first call — but it cannot
 * show the two things that make the choice: WHO the driver is, and how much of this
 * weekend is asking for attention. A row here carries the headshot, the livery, and the
 * flagged count, so the choice is made from the list instead of after it.
 *
 * Rows are grouped by race, because "same laps, same weather, same circuit" is the only
 * frame in which two drivers are comparable — the same reason the garage panel exists.
 *
 * Not a reinvented affordance for its own sake: it is a listbox with the listbox
 * keyboard contract (↑↓ Home End Enter Escape), light-dismiss, and the trigger returning
 * focus on close.
 */

export default function SessionPicker({ sessions = [], sessionId, onChoose, onIngested }) {
  const [open, setOpen] = useState(false)
  const root = useRef(null)
  const list = useRef(null)

  const current = sessions.find((s) => s.key === sessionId) ?? sessions[0]

  useEffect(() => {
    if (!open) return
    const onPointer = (event) => {
      if (!root.current?.contains(event.target)) setOpen(false)
    }
    document.addEventListener('pointerdown', onPointer)
    return () => document.removeEventListener('pointerdown', onPointer)
  }, [open])

  // Open lands focus on the selected row, so the keyboard user starts where they are
  // rather than at the top of a list of eight.
  useEffect(() => {
    if (!open) return
    const selected = list.current?.querySelector('[aria-selected="true"]')
    ;(selected ?? list.current?.querySelector('[role="option"]'))?.focus()
  }, [open])

  const close = ({ refocus = true } = {}) => {
    setOpen(false)
    if (refocus) root.current?.querySelector('.racepick__trigger')?.focus()
  }

  const onListKey = (event) => {
    const options = [...(list.current?.querySelectorAll('[role="option"]') ?? [])]
    const index = options.indexOf(document.activeElement)
    const move = { ArrowDown: index + 1, ArrowUp: index - 1, Home: 0, End: options.length - 1 }[event.key]
    if (move == null) return
    event.preventDefault()
    options[Math.max(0, Math.min(options.length - 1, move))]?.focus()
  }

  if (!current) return null

  // Group by race, preserving the incoming order (busiest driver-weekend first), then
  // float the race on screen to the top — scrolling to find where you already are is the
  // one thing a picker must never ask.
  const races = []
  for (const session of sessions) {
    let group = races.find((r) => r.gp === session.grandPrix)
    if (!group) races.push((group = { gp: session.grandPrix, rows: [] }))
    group.rows.push(session)
  }
  races.sort((a, b) => Number(b.gp === current.grandPrix) - Number(a.gp === current.grandPrix))

  const gp = splitGP(current.grandPrix)

  return (
    <div className="racepick" ref={root} onKeyDown={(e) => e.key === 'Escape' && open && close()}>
      <button
        type="button"
        className={`racepick__trigger${open ? ' is-open' : ''}`}
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => (open ? close({ refocus: false }) : setOpen(true))}
      >
        <span className="racepick__flag" aria-hidden="true">{flagOf(current.grandPrix)}</span>
        <span className="racepick__trigger-label">
          <span className="racepick__year num">{gp.year}</span> {gp.name}
        </span>
        <Chevron />
      </button>

      {open && (
        <div className="racepick__menu" role="listbox" aria-label="Driver weekend"
             ref={list} onKeyDown={onListKey}>
          {races.map((race) => {
            const parts = splitGP(race.gp)
            return (
              <div className="racepick__group" key={race.gp}>
                <div className="racepick__grouphead">
                  <span className="racepick__flag" aria-hidden="true">{flagOf(race.gp)}</span>
                  <span className="racepick__gp">
                    <span className="racepick__year num">{parts.year}</span> {parts.name}
                  </span>
                  <span className="racepick__drivers num">{race.rows.length} driver{race.rows.length > 1 ? 's' : ''}</span>
                </div>

                {race.rows.map((row) => {
                  const selected = row.key === sessionId
                  return (
                    <button
                      key={row.key}
                      type="button"
                      role="option"
                      aria-selected={selected}
                      className={`racepick__row${selected ? ' is-selected' : ''}`}
                      style={{ '--team': teamColor(row.team) }}
                      onClick={() => { onChoose(row.key); close() }}
                    >
                      <Headshot src={row.headshot} acronym={row.acronym} />
                      <span className="racepick__who">
                        <span className="racepick__acr">{row.acronym}</span>
                        <span className="racepick__team">{row.team ?? '—'}</span>
                      </span>
                      <span className="racepick__counts num">
                        {selected
                          ? <span className="racepick__viewing">On screen</span>
                          : row.flagged > 0 && (
                              <span className="racepick__flagged">{row.flagged} flagged</span>
                            )}
                        <span className="muted">{row.count} calls</span>
                      </span>
                    </button>
                  )
                })}
              </div>
            )
          })}

          <AddSession onIngested={onIngested} />
        </div>
      )}
    </div>
  )
}

/**
 * C1 / Any-Session Mode — run the pipeline on a driver-weekend the tool has never seen.
 *
 * THE GUARD RAIL IS THE POINT. This feature is additive and never sits in front of the
 * precomputed path: with no `VITE_API_BASE` there is no backend to run a pipeline, so the
 * control renders disabled and says why rather than offering a button that cannot work.
 * A demo build is the configuration this project is judged in, and PRODUCT.md's "the demo
 * must not be able to fail" is not satisfied by a feature that fails politely.
 *
 * The step list is the honest part of the wait. An ingest is minutes — rate-limited
 * OpenF1, a parquet pull, and a model load — and a spinner for that long reads as broken.
 * The backend reports which of the five steps it is on, so the wait shows progress that is
 * actually being made.
 */
function AddSession({ onIngested }) {
  const [race, setRace] = useState('')
  const [driver, setDriver] = useState('')
  const [job, setJob] = useState(null)
  const [error, setError] = useState(null)

  const live = Boolean(API_BASE)
  const running = job?.state === 'running'

  // Held in a ref so the poll below does not depend on the callback's identity. Callers
  // pass an inline arrow — App does — which is a new function on every render, and with
  // it in the dependency array the interval was torn down and recreated on each one. The
  // dashboard re-renders every frame while Replay Mode is running, so the 1.5s timer
  // never survived long enough to fire and a finished job sat on "running" forever.
  const onIngestedRef = useRef(onIngested)
  useEffect(() => {
    onIngestedRef.current = onIngested
  })

  // Poll while the job runs. Cleared on unmount and on state change, so closing the picker
  // mid-ingest does not leave a timer hitting the API forever.
  useEffect(() => {
    if (!running || !job?.id) return undefined
    let cancelled = false
    const timer = setInterval(async () => {
      try {
        const response = await fetch(`${API_BASE}/ingest/${job.id}`)
        if (!response.ok) throw new Error(`HTTP ${response.status}`)
        const next = await response.json()
        if (cancelled) return
        setJob(next)
        if (next.state === 'done') onIngestedRef.current?.()
      } catch (e) {
        if (!cancelled) setError(String(e.message ?? e))
      }
    }, 1500)
    return () => {
      cancelled = true
      clearInterval(timer)
    }
  }, [running, job?.id])

  const start = async () => {
    setError(null)
    try {
      const response = await fetch(`${API_BASE}/ingest`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ race_id: race.trim(), driver_id: driver.trim() }),
      })
      const payload = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(payload.error?.message ?? payload.detail ?? `HTTP ${response.status}`)
      setJob({ id: payload.job_id, state: 'running', step: '[step 0/5] starting', log_tail: [] })
    } catch (e) {
      setError(String(e.message ?? e))
    }
  }

  return (
    <div className="racepick__add">
      <div className="racepick__addhead">
        <span className="racepick__addtitle">Add a session</span>
        {!live && <span className="racepick__addbadge num">demo build — precomputed only</span>}
      </div>

      {live ? (
        <>
          <div className="racepick__addform">
            <input
              type="text"
              value={race}
              onChange={(e) => setRace(e.target.value)}
              placeholder="2023_Monaco_Grand_Prix"
              aria-label="Race id"
              disabled={running}
            />
            <input
              type="text"
              value={driver}
              onChange={(e) => setDriver(e.target.value)}
              placeholder="CARSAI01"
              aria-label="Driver id"
              disabled={running}
            />
            <button type="button" onClick={start} disabled={running || !race.trim() || !driver.trim()}>
              {running ? 'Running…' : 'Ingest'}
            </button>
          </div>

          {job && (
            <div className="racepick__addjob">
              <span className={`racepick__addstate racepick__addstate--${job.state}`}>
                {job.state}
              </span>{' '}
              <span className="num">{job.step}</span>
              {job.state === 'done' && (
                <p className="muted">
                  Fixtures written and the API reloaded. The session is in the list above —
                  the frontend needed no change to read it, which is the claim this feature
                  exists to make.
                </p>
              )}
              {job.state === 'failed' && (
                <ol className="racepick__addlog num">
                  {(job.log_tail ?? []).slice(-6).map((line, i) => <li key={i}>{line}</li>)}
                </ol>
              )}
            </div>
          )}
          {error && <p className="racepick__adderror">{error}</p>}
        </>
      ) : (
        <p className="muted">
          Running the pipeline needs the API. This build reads bundled fixtures, so the
          sessions above are the ones that ship with it. With <code>VITE_API_BASE</code> set,
          this becomes a race id and a driver id and the pipeline runs end to end.
        </p>
      )}
    </div>
  )
}

/**
 * The headshot is decoration over data that already reads without it, so a dead URL is
 * allowed to fail: the acronym monogram underneath is the actual identifier, and the
 * image sits on top of it only once it has loaded.
 */
export function Headshot({ src, acronym, className = '' }) {
  // 'idle' | 'ok' | 'fail'. The portraits are cut out on transparency, so the monogram has
  // to leave once the photo lands — otherwise the letters read through the shoulders.
  const [state, setState] = useState('idle')
  useEffect(() => { setState('idle') }, [src])

  return (
    <span className={`shot ${className}`}>
      {state !== 'ok' && <span className="shot__fallback num" aria-hidden="true">{acronym}</span>}
      {src && state !== 'fail' && (
        <img className="shot__img" src={src} alt="" loading="lazy" decoding="async"
             onLoad={() => setState('ok')} onError={() => setState('fail')} />
      )}
    </span>
  )
}

function Chevron() {
  return (
    <svg className="racepick__chev" viewBox="0 0 10 6" width="10" height="6" aria-hidden="true">
      <path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.6" />
    </svg>
  )
}
