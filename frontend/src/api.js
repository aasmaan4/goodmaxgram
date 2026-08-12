/**
 * Data access with a designed offline path.
 *
 * Order: live backend (VITE_API_BASE) -> bundled fixtures -> honest error state.
 *
 * The fallback is not a hack. The HF Space is a free tier that sleeps on inactivity, and
 * a cold start is a full container boot. A demo that shows a spinner for 40 seconds has
 * failed regardless of how correct the backend is. So the same fixtures the API serves
 * ship as static JSON, and the UI reports which source it is reading — it never pretends
 * bundled data is live.
 */

const BASE = (import.meta.env.VITE_API_BASE ?? '').replace(/\/$/, '')
const TIMEOUT_MS = 6000

export const SOURCE = {
  LIVE: 'live',
  BUNDLED: 'bundled',
}

async function fetchJson(url, { timeout = TIMEOUT_MS } = {}) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeout)
  try {
    const response = await fetch(url, { signal: controller.signal })
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    return await response.json()
  } finally {
    clearTimeout(timer)
  }
}

async function fromBundle() {
  const index = await fetchJson('/fixtures/index.json')
  const clips = await Promise.all(
    index.clips.map((name) => fetchJson(`/fixtures/${name}`))
  )
  const session = index.sessions.length
    ? await fetchJson(`/fixtures/${index.sessions[0]}`)
    : null
  return { clips, session, source: SOURCE.BUNDLED }
}

async function fromBackend() {
  const version = await fetchJson(`${BASE}/version`)
  const index = await fetchJson(`${BASE}/clips`)
  const clips = await Promise.all(
    index.map((row) => fetchJson(`${BASE}/clips/${encodeURIComponent(row.clip_id)}`))
  )

  let session = null
  const first = clips[0]?.identity
  if (first?.session_key != null && first?.driver_number != null) {
    try {
      session = await fetchJson(`${BASE}/session/${first.session_key}/${first.driver_number}`)
    } catch {
      // A missing session fixture is survivable — every panel except the lap chart
      // reads from the clips. Degrade, don't fail.
      session = null
    }
  }
  return { clips, session, version, source: SOURCE.LIVE }
}

export async function loadSession() {
  if (BASE) {
    try {
      return await fromBackend()
    } catch (error) {
      // Fall through to the bundle, but keep the reason so the UI can state it.
      const bundle = await fromBundle()
      return { ...bundle, degradedFrom: BASE, reason: String(error.message ?? error) }
    }
  }
  return fromBundle()
}

export const API_BASE = BASE
