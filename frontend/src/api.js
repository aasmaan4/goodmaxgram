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

// Scoring an upload needs torch, transformers and ~1.2 GB of model weights (docs/deploy.md).
// A Vercel function caps at 250 MB unzipped, so the deployed API physically cannot carry the
// live path however it is configured — that is a platform ceiling, not a flag someone forgot.
// VITE_LIVE_API_BASE points /analyze at a host that CAN hold the models (the repo's Dockerfile
// built with PREFETCH_MODELS=1, on a Space/Render/Fly), while every read-only route keeps
// coming from VITE_API_BASE. Unset, it collapses to BASE and nothing changes.
const LIVE = (import.meta.env.VITE_LIVE_API_BASE ?? '').replace(/\/$/, '')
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

/**
 * Run `jobs` with at most `limit` in flight.
 *
 * A browser will not open 900 sockets: `Promise.all` over the whole corpus returned
 * ERR_INSUFFICIENT_RESOURCES and the app showed its error state. Everything that fans out
 * over the corpus goes through here.
 */
async function pooled(items, limit, worker) {
  const out = new Array(items.length)
  let next = 0
  const runners = Array.from({ length: Math.min(limit, items.length) }, async () => {
    while (next < items.length) {
      const i = next++
      out[i] = await worker(items[i], i)
    }
  })
  await Promise.all(runners)
  return out
}

/**
 * The corpus, as summaries. One request, whatever the corpus size.
 *
 * `catalog.json` is written by scripts/sync-fixtures.mjs and its entries are clip-shaped,
 * so everything that reads across the corpus keeps working on `identity` / `fusion`.
 * Full fixtures for the session on screen arrive later, via `loadSessionDetail`.
 */
async function fromBundle() {
  const clips = await fetchJson('/fixtures/catalog.json', { timeout: 20000 })
  return { clips, sessions: [], source: SOURCE.BUNDLED }
}

/** Everything the dashboard needs for ONE driver-weekend: the session, and its clips. */
export async function loadSessionDetail(key, { base = BASE } = {}) {
  if (base) {
    // The live API keys sessions by (session_key, driver_number), not by our filename key,
    // so the caller passes the identity it already has from the catalog.
    throw new Error('loadSessionDetail: live path uses loadSessionDetailLive')
  }
  const payload = await fetchJson(`/fixtures/session__${key}.json`, { timeout: 20000 })
  const ids = (payload.clips ?? []).map((c) => c.clip_id).filter(Boolean)
  const clips = (
    await pooled(ids, 8, async (id) => {
      try {
        return await fetchJson(`/fixtures/clip__${encodeURIComponent(id)}.json`)
      } catch {
        // One unreadable clip must not take the session down with it.
        return null
      }
    })
  ).filter(Boolean)
  return { key, payload, clips }
}

/**
 * The live API's own index is already a list of summaries, so it plays the part
 * `catalog.json` plays offline: one request for the corpus, details on demand.
 */
async function fromBackend() {
  const version = await fetchJson(`${BASE}/version`)
  const index = await fetchJson(`${BASE}/clips`, { timeout: 20000 })
  return { clips: index, sessions: [], version, source: SOURCE.LIVE }
}

/** `loadSessionDetail` for the live API, which keys sessions by session_key/driver_number. */
export async function loadSessionDetailLive(key, identity) {
  const { session_key, driver_number } = identity ?? {}
  let payload = null
  if (session_key != null && driver_number != null) {
    try {
      payload = await fetchJson(`${BASE}/session/${session_key}/${driver_number}`, { timeout: 20000 })
    } catch {
      // Survivable: every panel except the lap chart reads from the clips.
      payload = null
    }
  }
  const ids = (payload?.clips ?? []).map((c) => c.clip_id).filter(Boolean)
  const clips = (
    await pooled(ids, 8, async (id) => {
      try {
        return await fetchJson(`${BASE}/clips/${encodeURIComponent(id)}`)
      } catch {
        return null
      }
    })
  ).filter(Boolean)
  return { key, payload, clips }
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

// Where POST /analyze goes. Falls back to BASE so a single-origin deploy (or a local
// `ENABLE_LIVE=1 uvicorn` on :7860) behaves exactly as before.
export const LIVE_API_BASE = LIVE || BASE

// Whether an upload can be scored at all. A dedicated live host is only ever configured to
// run inference, so its presence is the answer; otherwise defer to what /version reports.
export const hasLiveHost = Boolean(LIVE)
