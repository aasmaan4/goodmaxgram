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

/**
 * A clip and a session fixture belong together when they name the same race AND the same
 * driver. Both halves matter: 2023 Monaco appears twice in the corpus, once for Russell
 * and once for Sainz, so keying on race alone would merge two drivers into one session.
 */
export function sessionKeyOf(identity) {
  return `${identity.race_id}__${identity.driver_id}`
}

function sessionKeyOfFilename(name) {
  return name.replace(/^session__/, '').replace(/\.json$/, '')
}

async function fromBundle() {
  const index = await fetchJson('/fixtures/index.json')
  const clips = await Promise.all(
    index.clips.map((name) => fetchJson(`/fixtures/${name}`))
  )
  // Every session, not just the first. The corpus sweep took this from one session to
  // five, and loading `sessions[0]` while showing every clip put three different races on
  // one screen: a Norris header, a 47-clip list spanning five drivers, and a lap chart
  // belonging to Piastri at Mexico City.
  const sessions = await Promise.all(
    (index.sessions ?? []).map(async (name) => ({
      key: sessionKeyOfFilename(name),
      payload: await fetchJson(`/fixtures/${name}`),
    }))
  )
  return { clips, sessions, source: SOURCE.BUNDLED }
}

async function fromBackend() {
  const version = await fetchJson(`${BASE}/version`)
  const index = await fetchJson(`${BASE}/clips`)
  const clips = await Promise.all(
    index.map((row) => fetchJson(`${BASE}/clips/${encodeURIComponent(row.clip_id)}`))
  )

  // One request per distinct (session_key, driver_number) the clips actually reference,
  // deduped — the backend serves a session per driver, and the corpus now spans several.
  const pairs = new Map()
  for (const clip of clips) {
    const { session_key, driver_number } = clip.identity ?? {}
    if (session_key == null || driver_number == null) continue
    pairs.set(`${session_key}/${driver_number}`, { session_key, driver_number, identity: clip.identity })
  }

  const sessions = (
    await Promise.all(
      [...pairs.values()].map(async ({ session_key, driver_number, identity }) => {
        try {
          return {
            key: sessionKeyOf(identity),
            payload: await fetchJson(`${BASE}/session/${session_key}/${driver_number}`),
          }
        } catch {
          // A missing session fixture is survivable — every panel except the lap chart
          // reads from the clips. Degrade, don't fail.
          return null
        }
      })
    )
  ).filter(Boolean)

  return { clips, sessions, version, source: SOURCE.LIVE }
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

/**
 * The model card the methodology route renders.
 *
 * Bundled only, never fetched from the backend, and that is deliberate rather than an
 * omission: it is extracted at BUILD time from backend/fusion.py and the generated
 * reports in eval/ by frontend/scripts/sync-fixtures.mjs. So the page shows the weights
 * and thresholds of the code that produced the fixtures beside it, and cannot drift from
 * them the way a hand-written doc does.
 */
export async function loadMethodology() {
  return fetchJson('/fixtures/methodology.json')
}

export const API_BASE = BASE
