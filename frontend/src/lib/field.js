/**
 * Reading the packed field positions.
 *
 * The buffer written by scripts/18_fetch_field.py is a flat Int16Array, frame-major:
 *
 *     [ f0 d0 x, f0 d0 y, f0 d1 x, f0 d1 y, ..., f1 d0 x, ... ]
 *
 * Frame-major because the reader always wants one INSTANT across ALL drivers, which makes
 * a frame a contiguous slice.
 *
 * The critical property of positionsAt(): it reads exactly two frames no matter how fast
 * the replay is running. At 600x, one real second covers 1,200 data frames — a loop over
 * them would collapse the frame rate for no visual gain. Sample, never iterate.
 */

const cache = new Map()

/** Load and cache one race's field. Safe to call repeatedly; the fetch happens once. */
export async function loadField(raceId) {
  if (cache.has(raceId)) return cache.get(raceId)

  const promise = (async () => {
    const [manifest, buffer] = await Promise.all([
      fetch(`/field/field__${raceId}.json`).then((r) => {
        if (!r.ok) throw new Error(`no field data for ${raceId}`)
        return r.json()
      }),
      fetch(`/field/field__${raceId}.bin`).then((r) => {
        if (!r.ok) throw new Error(`no field buffer for ${raceId}`)
        return r.arrayBuffer()
      }),
    ])
    return { ...manifest, buf: new Int16Array(buffer) }
  })()

  cache.set(raceId, promise)
  // A failed load must not poison the cache — a retry should be able to succeed.
  promise.catch(() => cache.delete(raceId))
  return promise
}

/** Grid-wide radio traffic. Absent file is not an error: the sim degrades to cars only. */
export async function loadRadio(raceId) {
  try {
    const response = await fetch(`/field/radio__${raceId}.json`)
    if (!response.ok) return { calls: [] }
    return await response.json()
  } catch {
    return { calls: [] }
  }
}

/**
 * Every car's position at an instant, in world coordinates.
 *
 * `visible: false` means the car has no position at this instant — in the garage, in the
 * pit lane below the tracking threshold, or retired. It must NOT be drawn on track. The
 * packer left a null there on purpose rather than interpolating across the gap, and
 * drawing a guessed position is the fake telemetry PRODUCT.md names as the anti-reference.
 *
 * @param {object} field   from loadField()
 * @param {number} epochMs UTC milliseconds
 */
export function positionsAt(field, epochMs) {
  if (!field || !Number.isFinite(epochMs)) return []
  const { buf, drivers, frames, hz, t0_epoch: t0, scale, origin, null_sentinel: NULL } = field

  const t = ((epochMs - t0) / 1000) * hz
  if (!Number.isFinite(t) || t < 0 || t > frames - 1) return []

  const f0 = Math.min(Math.floor(t), frames - 1)
  const f1 = Math.min(f0 + 1, frames - 1)
  const mix = f1 === f0 ? 0 : t - f0
  const stride = drivers.length * 2

  const out = []
  for (let i = 0; i < drivers.length; i += 1) {
    const a = f0 * stride + i * 2
    const b = f1 * stride + i * 2
    // The second frame only matters when we are actually interpolating. On an exact frame
    // hit — mix === 0, which includes the last frame, where f1 === f0 — requiring it too
    // would hide a car that has a real position, one frame before it enters a gap.
    if (buf[a] === NULL || (mix > 0 && buf[b] === NULL)) {
      out.push({ ...drivers[i], visible: false })
      continue
    }
    const qx = buf[a] * (1 - mix) + buf[b] * mix
    const qy = buf[a + 1] * (1 - mix) + buf[b + 1] * mix
    out.push({
      ...drivers[i],
      visible: true,
      x: qx * scale + origin[0],
      y: qy * scale + origin[1],
    })
  }
  return out
}

/**
 * Radio events that should be lit up right now.
 *
 * The hold is expressed in REAL seconds and converted to session time using the replay
 * speed, so a pulse lasts the same ~2.5 seconds on screen whether the session is running
 * at 60x or 600x. Without this the pulse at 600x would be four milliseconds long — the
 * radio layer would be invisible at exactly the speed a demo runs at.
 *
 * Stateless on purpose: it is a pure function of the clock, so scrubbing backwards
 * re-lights exactly the events that were lit the first time through.
 */
const HOLD_REAL_MS = 2500

export function activeRadio(events, nowMs, speed) {
  const hold = HOLD_REAL_MS * Math.max(1, speed)
  return events.filter((e) => e.at <= nowMs && nowMs - e.at < hold)
}
