/**
 * Replay Mode's clock. Issue #11.
 *
 * The whole feature is state over a timeline — no extra inference, no fetching, no
 * latency risk. Every panel already renders from precomputed fixtures, so replaying the
 * session is a matter of deciding WHICH of those fixtures exist yet at a given instant.
 *
 * One UTC clock drives everything. Lap boundaries come from `laps[].date_start` and radio
 * from `clips[].message_timestamp_utc`, both of which are real session timestamps — so
 * position, tyre age, gaps, flags and voice advance together because they are all being
 * read off the same instant, not because three separate animations were tuned to agree.
 *
 * Deriving lap boundaries from `lap_duration` instead would drift: 70 laps of rounding,
 * against clip timestamps that do not drift at all.
 */

import { isReadable } from './format.js'

/** Parse a UTC ISO string to epoch ms. Returns null rather than NaN, per schema rule 3. */
export function toEpoch(value) {
  if (!value) return null
  const ms = Date.parse(value)
  return Number.isFinite(ms) ? ms : null
}

/**
 * The session's span, from the first lap (or first radio call, whichever is earlier) to
 * the end of the last lap.
 *
 * Radio can legitimately precede lap 1 — the formation lap and the grid are full of it —
 * so starting at the first lap would silently swallow those clips. A replay that drops
 * data is worse than no replay.
 */
export function sessionWindow(laps = [], clips = []) {
  const lapStarts = laps.map((l) => toEpoch(l.date_start)).filter((v) => v !== null)
  const clipStamps = clips.map((c) => toEpoch(c.message_timestamp_utc)).filter((v) => v !== null)
  if (!lapStarts.length && !clipStamps.length) return null

  const start = Math.min(...[...lapStarts, ...clipStamps])
  const lastLap = laps[laps.length - 1]
  const lastLapEnd =
    toEpoch(lastLap?.date_start) !== null
      ? toEpoch(lastLap.date_start) + (Number(lastLap?.lap_duration) || 0) * 1000
      : null
  const end = Math.max(...[...clipStamps, ...(lastLapEnd !== null ? [lastLapEnd] : [start])])

  return end > start ? { start, end } : null
}

/** The lap in progress at `now` — the last one whose start has passed. */
export function lapAt(laps = [], now) {
  let current = null
  for (const lap of laps) {
    const started = toEpoch(lap.date_start)
    if (started === null || started > now) continue
    if (!current || toEpoch(current.date_start) < started) current = lap
  }
  return current
}

/** Clips whose radio has already come in, oldest first. */
export function clipsUpTo(clips = [], now) {
  return clips
    .filter((c) => {
      const at = toEpoch(c.message_timestamp_utc)
      return at !== null && at <= now
    })
    .sort((a, b) => toEpoch(a.message_timestamp_utc) - toEpoch(b.message_timestamp_utc))
}

/**
 * The clip that arrives strictly between two instants, if any.
 *
 * This is what pause-on-alert watches. It takes the previous instant as an argument
 * rather than tracking "have I seen this one" internally, because scrubbing backwards
 * must be able to re-arm an alert that already fired.
 */
export function arrivalsBetween(clips = [], from, to) {
  if (to <= from) return []
  return clips.filter((c) => {
    const at = toEpoch(c.message_timestamp_utc)
    return at !== null && at > from && at <= to
  })
}

/** Does this clip deserve to stop the replay? CALM and unreadable clips do not. */
export function isAlerting(clip) {
  if (!clip) return false
  if (clip.label === 'CALM' || !isReadable(clip.label)) return false
  return Math.abs(Number(clip.arousal) || 0) >= 1.0
}

/** Race clock as mm:ss elapsed from the session start — the frame a viewer thinks in. */
export function elapsed(now, start) {
  const seconds = Math.max(0, Math.floor((now - start) / 1000))
  const minutes = Math.floor(seconds / 60)
  return `${String(minutes).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`
}

export const SPEEDS = [60, 240, 600]
