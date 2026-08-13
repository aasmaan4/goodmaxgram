/** Shared vocabulary. One hue, one meaning, everywhere (DESIGN.md: colour is protocol). */

export const QUADRANT = {
  STRESSED: {
    color: 'var(--q-stressed)',
    gloss: 'activated · negative',
    hint: 'fast, sharp, clipped',
  },
  ENERGISED: {
    color: 'var(--q-energised)',
    gloss: 'activated · positive',
    hint: 'fast but upbeat',
  },
  CALM: {
    color: 'var(--q-calm)',
    gloss: 'settled',
    hint: 'steady, unhurried, level',
  },
  FATIGUED: {
    color: 'var(--q-fatigued)',
    gloss: 'depleted · negative',
    hint: 'slow, flat, quiet, gappy',
  },
  UNCERTAIN: {
    color: 'var(--q-uncertain)',
    gloss: 'declined to label',
    hint: 'not enough signal to judge',
  },
}

/**
 * Flags are shown, never hidden. PRODUCT.md: an instrument that hides its error bars is
 * a toy. Each carries a plain-language reason so a judge does not have to read the schema.
 */
export const FLAG_COPY = {
  baseline_unstable: {
    short: 'Baseline provisional',
    why: 'fewer than 8 driver clips to compare against',
  },
  insufficient_speech: {
    short: 'Insufficient speech',
    why: 'under ~1.5s of voiced audio — forced to UNCERTAIN',
  },
  low_snr: {
    short: 'Low SNR',
    why: 'noisy channel, confidence reduced',
  },
  confounded: {
    short: 'Lap confounded',
    why: 'safety car, rain or pit — lap delta not attributable',
  },
  whisper_hallucination_suspected: {
    short: 'Transcript suspect',
    why: 'ASR output implausible for this duration',
  },
  // C33. The loudest flag in the set, because it undermines the segment itself rather
  // than qualifying the reading taken from it.
  speaker_suspect: {
    short: 'Speaker suspect',
    why: 'pitch sits in the minority cluster of this driver — the segment may not be them',
  },
}

export const FEATURE_COPY = {
  ser_arousal: 'SER arousal',
  f0_mean: 'Pitch (mean)',
  f0_std: 'Pitch variability',
  articulation_rate: 'Articulation rate',
  pause_ratio: 'Pause ratio',
  rms_mean: 'Loudness',
  jitter: 'Jitter',
  shimmer: 'Shimmer',
}

export const COMPOUND = {
  SOFT: { color: 'var(--tyre-soft)', letter: 'S' },
  MEDIUM: { color: 'var(--tyre-medium)', letter: 'M' },
  HARD: { color: 'var(--tyre-hard)', letter: 'H' },
  INTERMEDIATE: { color: 'var(--tyre-intermediate)', letter: 'I' },
  WET: { color: 'var(--tyre-wet)', letter: 'W' },
}

/** Null renders as an em dash. Never 0 — a missing value shown as zero is a lie. */
export function num(value, digits = 2, suffix = '') {
  if (value == null || Number.isNaN(value)) return '—'
  return `${value.toFixed(digits)}${suffix}`
}

export function lapTime(seconds) {
  if (seconds == null) return '—'
  const minutes = Math.floor(seconds / 60)
  const rest = seconds - minutes * 60
  return minutes > 0 ? `${minutes}:${rest.toFixed(3).padStart(6, '0')}` : rest.toFixed(3)
}

export function clockUTC(iso) {
  if (!iso) return '—'
  // Timestamps are UTC with an explicit offset (schema rule 5). Render the wall clock,
  // not a locale-shifted one — the whole join depends on this being unambiguous.
  return `${iso.slice(11, 19)}Z`
}
