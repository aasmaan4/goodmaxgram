/**
 * Identity chrome only: team liveries and circuit flags.
 *
 * These hues are DELIBERATELY quarantined from the quadrant ramp. Colour is protocol in
 * this interface (DESIGN.md), so a team colour never touches a reading — it appears on the
 * driver header, the avatar ring and the picker rows, and nowhere a quadrant hue can sit
 * beside it. The header already carried McLaren papaya hardcoded; this only makes the same
 * gesture correct for the other four drivers in the corpus.
 */

// Hue is the livery; lightness is not negotiable. Every one of these sits at or above
// L 0.63 so the acronym it colours clears 4.5:1 on --surface-2 — Red Bull navy and
// Ferrari red are both darker than this in reality, and both would have failed.
const TEAMS = {
  'red bull racing': 'oklch(0.66 0.17 262)',
  mclaren: 'oklch(0.76 0.19 62)',
  mercedes: 'oklch(0.82 0.15 178)',
  ferrari: 'oklch(0.66 0.22 27)',
  'aston martin': 'oklch(0.68 0.14 168)',
  alpine: 'oklch(0.78 0.14 355)',
  williams: 'oklch(0.74 0.13 240)',
  haas: 'oklch(0.80 0.01 250)',
  'kick sauber': 'oklch(0.80 0.22 145)',
  'alfa romeo': 'oklch(0.64 0.20 20)',
  rb: 'oklch(0.68 0.16 268)',
  alphatauri: 'oklch(0.72 0.03 250)',
}

/** Falls back to the neutral brand accent rather than inventing a hue for a team we
 *  have no livery for — a wrong team colour is worse than no team colour. */
export function teamColor(teamName) {
  if (!teamName) return 'var(--ink-2)'
  const key = teamName.toLowerCase()
  return TEAMS[key] ?? Object.entries(TEAMS).find(([n]) => key.includes(n))?.[1] ?? 'var(--ink-2)'
}

// Keyed on the grand prix name, which is the only geography the schema carries.
const FLAGS = [
  [/hungar/i, '🇭🇺'],
  [/monaco/i, '🇲🇨'],
  [/miami|united states|las vegas|austin/i, '🇺🇸'],
  [/mexic/i, '🇲🇽'],
  [/brazil|s(a|ã)o paulo|interlagos/i, '🇧🇷'],
  [/british|silverstone/i, '🇬🇧'],
  [/itali|imola|emilia|monza/i, '🇮🇹'],
  [/spanish|catal|madrid/i, '🇪🇸'],
  [/belgian|spa/i, '🇧🇪'],
  [/dutch|zandvoort/i, '🇳🇱'],
  [/austri|red bull ring/i, '🇦🇹'],
  [/japan|suzuka/i, '🇯🇵'],
  [/singapore/i, '🇸🇬'],
  [/qatar/i, '🇶🇦'],
  [/abu dhabi/i, '🇦🇪'],
  [/saudi|jeddah/i, '🇸🇦'],
  [/bahrain|sakhir/i, '🇧🇭'],
  [/australi|melbourne/i, '🇦🇺'],
  [/canad|montr(e|é)al/i, '🇨🇦'],
  [/chin|shanghai/i, '🇨🇳'],
  [/azerbaijan|baku/i, '🇦🇿'],
  [/french|paul ricard/i, '🇫🇷'],
]

export const flagOf = (grandPrix = '') =>
  FLAGS.find(([pattern]) => pattern.test(grandPrix))?.[1] ?? '🏁'

/** "2024 Hungarian Grand Prix" → { year: '2024', name: 'Hungarian Grand Prix' }.
 *  The year is chrome and the circuit is the label, so they get different weights. */
export function splitGP(grandPrix = '') {
  const match = /^(\d{4})\s+(.*)$/.exec(grandPrix)
  return match ? { year: match[1], name: match[2] } : { year: '', name: grandPrix }
}
