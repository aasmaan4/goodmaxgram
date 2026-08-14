/**
 * Copy precomputed fixtures into public/ so the deployed frontend works with the
 * backend unreachable.
 *
 * PRODUCT.md principle 6: the demo must not be able to fail. The HF Space is a free
 * tier that sleeps, and a cold start is a full container boot — long enough that a
 * judge assumes the app is broken. So the same fixtures the API serves are also bundled
 * as static JSON, and the UI falls back to them and says so.
 *
 * Runs automatically via predev / prebuild.
 */

import { cp, mkdir, readdir, writeFile, rm } from 'node:fs/promises'
import { existsSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const repo = path.resolve(here, '..', '..')
const source = path.join(repo, 'data', 'fixtures')
const target = path.join(repo, 'frontend', 'public', 'fixtures')

if (!existsSync(source)) {
  console.warn('[fixtures] data/fixtures does not exist — run `make score` first.')
  console.warn('[fixtures] the app will still build and will show its empty state.')
  process.exit(0)
}

await rm(target, { recursive: true, force: true })
await mkdir(target, { recursive: true })
await cp(source, target, { recursive: true })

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
await writeFile(
  path.join(target, 'index.json'),
  JSON.stringify({ clips, sessions, generated_from: 'data/fixtures' }, null, 2) + '\n'
)

console.log(`[fixtures] ${clips.length} clips, ${sessions.length} sessions -> public/fixtures/`)
if (skipped > 0) {
  console.warn(
    `[fixtures] skipped ${skipped} duplicate "name N.json" file(s). They are Finder/iCloud ` +
      `copies in data/fixtures — delete them at the source.`
  )
}
