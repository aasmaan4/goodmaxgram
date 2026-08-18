/**
 * Assemble everything public/ needs at build time: the precomputed fixtures, and the
 * model card the methodology route reads.
 *
 * PRODUCT.md principle 6: the demo must not be able to fail. The HF Space is a free
 * tier that sleeps, and a cold start is a full container boot — long enough that a
 * judge assumes the app is broken. So the same fixtures the API serves are also bundled
 * as static JSON, and the UI falls back to them and says so.
 *
 * Runs automatically via predev / prebuild.
 */

import { cp, mkdir, readdir, readFile, writeFile, rm } from 'node:fs/promises'
import { existsSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const repo = path.resolve(here, '..', '..')
const source = path.join(repo, 'data', 'fixtures')
const target = path.join(repo, 'frontend', 'public', 'fixtures')

// --- the model card ---------------------------------------------------------
//
// WHY THIS IS EXTRACTED RATHER THAN TYPED. The methodology page renders the fusion
// weights, the thresholds and the eval headlines. Every one of those is a number that
// already exists somewhere authoritative — backend/fusion.py, scripts/07_extract_features.py,
// the generated reports in eval/ — and a second copy in JSX is a copy that goes stale
// silently. A doc that drifts is the exact failure C3 exists to fix, so a page written to
// replace docs must not reintroduce it.
//
// So the constants are read out of the sources at build time. If a source moves and a
// pattern stops matching, this THROWS and the build fails. That is the point: a page
// showing weights that no longer match the model is worse than no page.

async function readSource(relative) {
  return readFile(path.join(repo, relative), 'utf8')
}

/** One `NAME = 1.23` constant. Throws rather than defaulting — a wrong number is worse. */
function constant(text, name, where) {
  const found = text.match(new RegExp(`^${name}\\s*=\\s*(-?[\\d.]+)`, 'm'))
  if (!found) throw new Error(`[methodology] ${name} not found in ${where}`)
  return Number(found[1])
}

/** One `NAME = { "a": 0.1, ... }` dict, in source order — the table renders in that order. */
function weightDict(text, name, where) {
  const block = text.match(new RegExp(`^${name}\\s*=\\s*\\{([^}]*)\\}`, 'm'))
  if (!block) throw new Error(`[methodology] ${name} not found in ${where}`)
  const entries = [...block[1].matchAll(/"([a-z0-9_]+)"\s*:\s*(-?[\d.]+)/g)]
    .map(([, key, value]) => [key, Number(value)])
  if (!entries.length) throw new Error(`[methodology] ${name} parsed empty in ${where}`)
  return Object.fromEntries(entries)
}

/**
 * A value out of a generated report in eval/, scoped to one `##` section.
 *
 * Scoped because the reports repeat row labels on purpose — eval/ser.md has an
 * "Accuracy" row under both Arousal and Valence, and an unscoped match would silently
 * take whichever came first. `section: null` scopes to the preamble, before the first
 * `##`, which is where eval/asr.md puts its summary table.
 */
function reportValue(text, section, label, where) {
  const start = section === null ? 0 : text.indexOf(`## ${section}`)
  if (start < 0) throw new Error(`[methodology] section "${section}" not in ${where}`)
  const rest = text.slice(start)
  const end = rest.indexOf('\n## ', 1)
  const scope = end < 0 ? rest : rest.slice(0, end)
  const row = scope.match(
    new RegExp(`^\\|\\s*${label.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}[^|]*\\|\\s*\\**([^|*]+)\\**\\s*\\|`, 'm')
  )
  if (!row) throw new Error(`[methodology] row "${label}" not under "${section}" in ${where}`)
  return row[1].trim()
}

/** A generated report that has not been run yet is absent, not a build failure. */
async function optionalReport(relative, extract) {
  if (!existsSync(path.join(repo, relative))) {
    console.warn(`[methodology] ${relative} missing — that section renders as "not run".`)
    return null
  }
  const text = await readSource(relative)
  try {
    return extract(text)
  } catch (error) {
    // A report that exists but no longer parses IS a failure: it means the report format
    // moved and the page would otherwise quietly drop a number it claims to show.
    throw error
  }
}

// Cleared first, and never again below — everything public/fixtures/ holds is written by
// this script, so one wipe at the top is the whole story.
await rm(target, { recursive: true, force: true })
await mkdir(target, { recursive: true })

const fusionPy = await readSource('backend/fusion.py')
const featuresPy = await readSource('scripts/07_extract_features.py')

const methodology = {
  generated_at: new Date().toISOString(),
  // Every value below names the file it was lifted from, so the page can cite its own
  // source and a reader can go check.
  sources: {
    fusion: 'backend/fusion.py',
    gate: 'scripts/07_extract_features.py',
    known_answer: 'eval/report.md',
    generalisation: 'eval/generalisation.md',
    asr: 'eval/asr.md',
    ser: 'eval/ser.md',
  },
  fusion: {
    arousal_weights: weightDict(fusionPy, 'AROUSAL_WEIGHTS', 'backend/fusion.py'),
    strain_weights: weightDict(fusionPy, 'STRAIN_WEIGHTS', 'backend/fusion.py'),
    valence: {
      ser_weight: constant(fusionPy, 'VALENCE_SER_WEIGHT', 'backend/fusion.py'),
      text_weight: constant(fusionPy, 'VALENCE_TEXT_WEIGHT', 'backend/fusion.py'),
      personal_offset: constant(fusionPy, 'VALENCE_PERSONAL_OFFSET', 'backend/fusion.py'),
      ser_neutral: constant(fusionPy, 'SER_NEUTRAL', 'backend/fusion.py'),
    },
    thresholds: {
      arousal: constant(fusionPy, 'AROUSAL_THRESHOLD', 'backend/fusion.py'),
      strain: constant(fusionPy, 'STRAIN_THRESHOLD', 'backend/fusion.py'),
      confidence_floor: constant(fusionPy, 'CONFIDENCE_FLOOR', 'backend/fusion.py'),
      min_baseline_n: constant(fusionPy, 'MIN_BASELINE_N', 'backend/fusion.py'),
      hnr_mismatch_z: constant(fusionPy, 'HNR_MISMATCH_Z', 'backend/fusion.py'),
      min_spread_fraction: constant(fusionPy, 'MIN_SPREAD_FRACTION', 'backend/fusion.py'),
    },
    gate: {
      min_voiced_fraction: constant(featuresPy, 'MIN_VOICED_FRACTION', 'scripts/07_extract_features.py'),
      // The voiced-time floor is a named constant now that fusion tapers confidence above
      // it instead of vetoing wholesale — it is read the same way as every other threshold
      // rather than regexed out of the insufficient_speech expression it used to be inline in.
      min_voiced_s: constant(featuresPy, 'MIN_VOICED_S', 'scripts/07_extract_features.py'),
    },
    bootstrap: {
      draws: constant(fusionPy, 'BOOTSTRAP_DRAWS', 'backend/fusion.py'),
      seed: constant(fusionPy, 'BOOTSTRAP_SEED', 'backend/fusion.py'),
    },
  },
  evaluation: {
    known_answer: await optionalReport('eval/report.md', (text) => {
      const overall = text.match(/\*\*Overall:\s*(\d+)\/(\d+)\s*predictions held/)
      if (!overall) throw new Error('[methodology] no "Overall: n/n" line in eval/report.md')
      return { held: Number(overall[1]), total: Number(overall[2]) }
    }),
    generalisation: await optionalReport('eval/generalisation.md', (text) => {
      const line = text.match(
        /\*\*Tuned weekend:\s*(\d+)%\.\s*Held-out weekends:\s*(\d+)%\*\*\s*across\s*(\d+)\s*weekend\(s\)\s*and\s*(\d+)\s*clips/
      )
      if (!line) throw new Error('[methodology] no tuned/held-out line in eval/generalisation.md')
      return {
        tuned_pct: Number(line[1]),
        held_out_pct: Number(line[2]),
        weekends: Number(line[3]),
        clips: Number(line[4]),
      }
    }),
    asr: await optionalReport('eval/asr.md', (text) => ({
      model: reportValue(text, null, 'Model', 'eval/asr.md').replace(/`/g, ''),
      corpus_wer: reportValue(text, null, 'Corpus WER', 'eval/asr.md'),
      clips: Number(reportValue(text, null, 'Clips', 'eval/asr.md')),
      degenerate: Number(reportValue(text, null, 'Flagged degenerate', 'eval/asr.md')),
    })),
    ser: await optionalReport('eval/ser.md', (text) => ({
      corpus: 'CREMA-D',
      clips: Number(reportValue(text, 'Arousal', 'n', 'eval/ser.md')),
      arousal_accuracy: reportValue(text, 'Arousal', 'Accuracy', 'eval/ser.md'),
      arousal_uar: reportValue(text, 'Arousal', 'UAR', 'eval/ser.md'),
      arousal_macro_f1: reportValue(text, 'Arousal', 'Macro-F1', 'eval/ser.md'),
      arousal_auc: reportValue(text, 'Arousal', 'AUC', 'eval/ser.md'),
      valence_accuracy: reportValue(text, 'Valence', 'Accuracy', 'eval/ser.md'),
      valence_uar: reportValue(text, 'Valence', 'UAR', 'eval/ser.md'),
      valence_macro_f1: reportValue(text, 'Valence', 'Macro-F1', 'eval/ser.md'),
      valence_auc: reportValue(text, 'Valence', 'AUC', 'eval/ser.md'),
    })),
  },
}

// The methodology card does not depend on data/fixtures, so it is written BEFORE the
// early exit below. A fresh clone with no scored clips still gets a working page that
// explains what the instrument would do.
await writeFile(
  path.join(target, 'methodology.json'),
  JSON.stringify(methodology, null, 2) + '\n'
)
console.log(
  `[methodology] model card -> public/fixtures/methodology.json ` +
    `(${Object.keys(methodology.fusion.arousal_weights).length} arousal weights, ` +
    `${Object.values(methodology.evaluation).filter(Boolean).length}/4 eval reports)`
)

if (!existsSync(source)) {
  console.warn('[fixtures] data/fixtures does not exist — run `make score` first.')
  console.warn('[fixtures] the app will still build and will show its empty state.')
  process.exit(0)
}

// Only .json is copied. A plain recursive copy also swept up the sweep/fetch logs that
// long runs leave in data/fixtures, and shipped them into the built site.
await cp(source, target, {
  recursive: true,
  filter: (from) => !from.endsWith('.log'),
})

// An index so the client can discover what exists without a directory listing.
//
// Finder and iCloud leave "name 2.json" copies of files they have touched, and a plain
// directory copy brings them along. That is invisible on the API — FixtureStore keys clips
// on clip_id and silently dedupes — but the offline path fetches every file this index
// lists, so each duplicated call appeared TWICE in the alert tower. The bundle exists to be
// the reliable path during a demo, so it is the one place that must not carry them.
//
// Excluded from the index rather than deleted from disk: this script does not own those
// files, and a build step that quietly removes things in `data/` is worse than one that
// ignores them.
const isCopy = (name) => / \d+\.json$/.test(name)
const all = (await readdir(target)).filter((f) => f.endsWith('.json'))
const files = all.filter((f) => !isCopy(f))
const skipped = all.length - files.length

const clips = files.filter((f) => f.startsWith('clip__'))
const sessions = files.filter((f) => f.startsWith('session__'))
// Race Mode's two extra fixture families, indexed by race_id rather than listed as files:
// both are per-RACE, not per-driver-weekend, and the client looks them up by the race the
// on-screen session belongs to. `grid__` is continuous whole-grid position (19), `circuit__`
// is the traced outline (20). Both are optional — a race without them still renders, it
// just cannot animate, so their absence must never fail a build.
const raceIds = (prefix) =>
  files.filter((f) => f.startsWith(prefix))
    .map((f) => f.slice(prefix.length, -'.json'.length))
const grids = raceIds('grid__')
const circuits = raceIds('circuit__')

await writeFile(
  path.join(target, 'index.json'),
  JSON.stringify({ clips, sessions, grids, circuits, generated_from: 'data/fixtures' }, null, 2) + '\n'
)

// --- the catalog ------------------------------------------------------------
//
// The client used to fetch every clip AND every session fixture up front. At 8 sessions
// that was 80 requests and nobody noticed; at 254 sessions it is 1,197 requests and 24 MB,
// and the browser gives up with ERR_INSUFFICIENT_RESOURCES before any of it arrives — the
// dashboard died completely the first time the corpus got large.
//
// So the corpus-wide views (the driver picker, the garage, race mode, the methodology
// counts) read ONE file of summaries instead. Entries are deliberately CLIP-SHAPED —
// `identity` / `fusion` / `context`, the same field paths a real fixture uses — so those
// components did not have to learn a second data shape.
//
// What is NOT here is what makes a fixture big: the waveform, the contributions, the
// per-lap arrays and the track outline. Those are fetched for the one session on screen.
const catalog = []
for (const name of clips) {
  const payload = JSON.parse(await readFile(path.join(target, name), 'utf8'))
  const id = payload.identity ?? {}
  catalog.push({
    identity: {
      clip_id: id.clip_id,
      driver_id: id.driver_id,
      driver_number: id.driver_number,
      driver_acronym: id.driver_acronym,
      driver_full_name: id.driver_full_name,
      team_name: id.team_name,
      headshot_url: id.headshot_url,
      grand_prix: id.grand_prix,
      race_id: id.race_id,
      session_key: id.session_key,
      session_date: id.session_date,
      message_timestamp_utc: id.message_timestamp_utc,
      lap_number: id.lap_number,
    },
    fusion: {
      label: payload.fusion?.label,
      arousal: payload.fusion?.arousal,
      valence: payload.fusion?.valence,
      confidence: payload.fusion?.confidence,
    },
    context: { track_position: payload.context?.track_position ?? null },
  })
}

await writeFile(path.join(target, 'catalog.json'), JSON.stringify(catalog))
const catalogKb = Math.round(Buffer.byteLength(JSON.stringify(catalog)) / 1024)
console.log(`[catalog] ${catalog.length} clip summaries -> public/fixtures/catalog.json (${catalogKb} KB)`)

console.log(
  `[fixtures] ${clips.length} clips, ${sessions.length} sessions, ` +
    `${grids.length} grid(s), ${circuits.length} circuit(s) -> public/fixtures/`
)
if (skipped > 0) {
  console.warn(
    `[fixtures] skipped ${skipped} duplicate "name N.json" file(s). They are Finder/iCloud ` +
      `copies in data/fixtures — delete them at the source.`
  )
}

// --- field data (Race Simulation) -------------------------------------------
//
// Same contract as the fixtures above: data/field/ is the source of truth, public/field/
// is generated, and public/field/ is gitignored so the two cannot drift.
//
// Copied rather than imported because the .bin is fetched as an ArrayBuffer at runtime,
// not bundled. Race Simulation is opt-in and the buffer is ~1 MB per race; putting that in
// the dashboard's first paint would trade the thing this app is fastest at for a mode most
// visitors never open.

const fieldSource = path.join(repo, 'data', 'field')
const fieldTarget = path.join(repo, 'frontend', 'public', 'field')

await rm(fieldTarget, { recursive: true, force: true })
if (existsSync(fieldSource)) {
  await mkdir(fieldTarget, { recursive: true })
  await cp(fieldSource, fieldTarget, { recursive: true })
  const races = (await readdir(fieldTarget))
    .filter((f) => f.startsWith('field__') && f.endsWith('.json'))
    .map((f) => f.slice('field__'.length, -'.json'.length))
  await writeFile(
    path.join(fieldTarget, 'index.json'),
    JSON.stringify({ races, generated_from: 'data/field' }, null, 2) + '\n'
  )
  console.log(`[field] ${races.length} race(s) -> public/field/`)
} else {
  console.warn('[field] data/field does not exist — run `make field`. Race Simulation shows')
  console.warn('[field] its unavailable state rather than failing.')
}

// --- perturbed audio (C5, Adversarial Mode) ---------------------------------
//
// The grid JSON travels with the other fixtures above; only the audio needs copying, and
// it goes beside the built clips in public/audio/ so one <audio src> convention covers
// both. The perturbed files are derived from licence-sensitive source audio, so they live
// under data/clips/ with everything else that is gitignored and are rebuilt rather than
// committed — `python scripts/20_perturbation_grid.py`.
//
// Absent is not an error. Adversarial Mode renders its own "no grid for this clip" state,
// and the dashboard is unaffected.

const perturbSource = path.join(repo, 'data', 'clips', 'perturbed')
const perturbTarget = path.join(repo, 'frontend', 'public', 'audio', 'perturbed')

await rm(perturbTarget, { recursive: true, force: true })
if (existsSync(perturbSource)) {
  await mkdir(perturbTarget, { recursive: true })
  await cp(perturbSource, perturbTarget, { recursive: true })
  const count = (await readdir(perturbTarget)).filter((f) => f.endsWith('.mp3')).length
  console.log(`[perturb] ${count} perturbed clip(s) -> public/audio/perturbed/`)
} else {
  console.warn('[perturb] data/clips/perturbed does not exist — run')
  console.warn('[perturb] `python scripts/20_perturbation_grid.py` to build Adversarial Mode.')
}
