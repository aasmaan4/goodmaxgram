import { useEffect, useMemo, useState } from 'react'

/**
 * Continuous car positions for Race Mode, read off the grid fixture (scripts/19).
 *
 * The fixture stores x/y on a fixed 2 Hz grid with `null` where OpenF1 had no sample, so
 * time is implicit: slot = (now - start_utc) * hz. That keeps 20 drivers × ~12k slots to
 * two integer arrays each and means positioning a car is an index, not a search.
 *
 * WHAT THIS REFUSES TO DO. Between two real samples it interpolates linearly — at 2 Hz
 * that is half a second of straight line, which is honest at map scale. Across a gap
 * wider than `gap_hide_s` it returns nothing and the car disappears. That gap is a pit
 * stop, a retirement, or the car not being tracked, and drawing a smooth path through it
 * would invent a lap that was never driven. Absence is the true answer, so absence is
 * what it reports.
 */

export function useGridFixture(raceId, available = []) {
  const [grid, setGrid] = useState(null)
  const [status, setStatus] = useState('idle')

  useEffect(() => {
    if (!raceId || !available.includes(raceId)) {
      setGrid(null)
      setStatus('absent')
      return undefined
    }
    let cancelled = false
    setStatus('loading')
    fetch(`${import.meta.env.BASE_URL}fixtures/grid__${raceId}.json`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((payload) => {
        if (cancelled) return
        setGrid(payload)
        setStatus('ready')
      })
      .catch(() => {
        if (cancelled) return
        setGrid(null)
        setStatus('absent')
      })
    return () => { cancelled = true }
  }, [raceId, available])

  return { grid, status }
}

/** Positions for every driver at one instant, or null for a car with no usable fix. */
export function positionsAt(grid, nowMs) {
  if (!grid) return []
  const start = Date.parse(grid.start_utc)
  if (!Number.isFinite(start)) return []

  const hz = grid.hz
  const exact = ((nowMs - start) / 1000) * hz
  const slot = Math.floor(exact)
  const frac = exact - slot
  // Slots either side that may be joined: a fix this far apart is a real gap, not a
  // sampling hiccup, and the car is hidden instead of guessed.
  const reach = Math.max(1, Math.round(grid.gap_hide_s * hz))

  const out = []
  for (const driver of grid.drivers) {
    const { x, y } = driver
    if (slot < 0 || slot >= x.length) continue

    // Nearest real sample at or before `slot`, and at or after slot+1.
    let before = -1
    for (let i = slot; i >= 0 && slot - i <= reach; i--) {
      if (x[i] !== null) { before = i; break }
    }
    if (before < 0) continue

    let after = -1
    for (let i = slot + 1; i < x.length && i - slot <= reach; i++) {
      if (x[i] !== null) { after = i; break }
    }

    let px = x[before]
    let py = y[before]
    if (after > before && after - before <= reach) {
      // Where `slot` itself had no sample, `t` still lands the car correctly between the
      // two real fixes that bracket it, rather than pinning it to the earlier one.
      const t = (slot + frac - before) / (after - before)
      px = x[before] + (x[after] - x[before]) * t
      py = y[before] + (y[after] - y[before]) * t
    } else if (slot - before > 1) {
      // No sample ahead within reach and the one behind is already stale: the car is not
      // being tracked. Report it as absent rather than parking it on its last known point.
      continue
    }

    out.push({
      driver_number: driver.driver_number,
      acronym: driver.acronym,
      driver_full_name: driver.driver_full_name,
      team_name: driver.team_name,
      x: px,
      y: py,
    })
  }
  return out
}

/** The circuit outline traced from one real lap (scripts/20), when the race has one. */
export function useCircuit(raceId, available = []) {
  const [outline, setOutline] = useState(null)

  useEffect(() => {
    if (!raceId || !available.includes(raceId)) {
      setOutline(null)
      return undefined
    }
    let cancelled = false
    fetch(`${import.meta.env.BASE_URL}fixtures/circuit__${raceId}.json`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((payload) => { if (!cancelled) setOutline(payload.outline ?? null) })
      .catch(() => { if (!cancelled) setOutline(null) })
    return () => { cancelled = true }
  }, [raceId, available])

  return outline
}

/** Session window from the grid fixture, for a replay clock that predates any radio. */
export function gridWindow(grid) {
  if (!grid) return null
  const start = Date.parse(grid.start_utc)
  const end = Date.parse(grid.end_utc)
  return Number.isFinite(start) && Number.isFinite(end) && end > start ? { start, end } : null
}

export function useGridAvailability() {
  const [index, setIndex] = useState({ grids: [], circuits: [] })

  useEffect(() => {
    let cancelled = false
    fetch(`${import.meta.env.BASE_URL}fixtures/index.json`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((payload) => {
        if (cancelled) return
        setIndex({ grids: payload.grids ?? [], circuits: payload.circuits ?? [] })
      })
      .catch(() => {})
    return () => { cancelled = true }
  }, [])

  return useMemo(() => index, [index])
}
