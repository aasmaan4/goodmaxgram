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
const files = (await readdir(target)).filter((f) => f.endsWith('.json'))
const clips = files.filter((f) => f.startsWith('clip__'))
const sessions = files.filter((f) => f.startsWith('session__'))
await writeFile(
  path.join(target, 'index.json'),
  JSON.stringify({ clips, sessions, generated_from: 'data/fixtures' }, null, 2) + '\n'
)

console.log(`[fixtures] ${clips.length} clips, ${sessions.length} sessions -> public/fixtures/`)
