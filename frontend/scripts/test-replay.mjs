import { readFileSync } from 'node:fs'
/**
 * Tests for Replay Mode's clock. No test framework — plain asserts, matching
 * eval/test_fusion.py. Run with `node frontend/scripts/test-replay.mjs`.
 *
 * The failure modes here are all silent. A replay that starts at lap 1 quietly swallows
 * the grid radio; one that cannot re-arm an alert plays past the moment the demo exists
 * to show; one that treats a zero-confidence clip as an alert stops on a clip the fusion
 * layer explicitly could not read. None of them throw.
 */

import assert from 'node:assert/strict'
import {
  arrivalsBetween, clipsUpTo, elapsed, isAlerting, lapAt, sessionWindow, toEpoch,
} from '../src/lib/replay.js'

const PASSED = []
const FAILED = []

function check(name, fn) {
  try {
    fn()
    PASSED.push(name)
    console.log(`  ok   ${name}`)
  } catch (error) {
    FAILED.push(name)
    console.log(`  FAIL ${name}  — ${error.message}`)
  }
}

const iso = (s) => new Date(s * 1000).toISOString()
const laps = [
  { lap_number: 1, date_start: iso(1000), lap_duration: 90 },
  { lap_number: 2, date_start: iso(1090), lap_duration: 90 },
  { lap_number: 3, date_start: iso(1180), lap_duration: 90 },
]
const clips = [
  { clip_id: 'grid', message_timestamp_utc: iso(500), label: 'CALM', arousal: -0.2 },
  { clip_id: 'l1', message_timestamp_utc: iso(1050), label: 'STRESSED', arousal: 1.4 },
  { clip_id: 'l3', message_timestamp_utc: iso(1200), label: 'UNCERTAIN', arousal: -2.0 },
]

console.log('\nsession window')

check('starts at the earliest radio, not at lap 1', () => {
  const span = sessionWindow(laps, clips)
  assert.equal(span.start, 500 * 1000)
})

check('ends at the end of the final lap', () => {
  const span = sessionWindow(laps, clips)
  assert.equal(span.end, (1180 + 90) * 1000)
})

check('returns null when there is nothing to replay', () => {
  assert.equal(sessionWindow([], []), null)
})

check('a bad timestamp is null, never NaN — schema rule 3', () => {
  assert.equal(toEpoch('not a date'), null)
  assert.equal(toEpoch(null), null)
})

console.log('\nlap and clip lookup')

check('the lap in progress is the last one that started', () => {
  assert.equal(lapAt(laps, 1100 * 1000).lap_number, 2)
})

check('before lap 1 there is no lap, not lap 1', () => {
  assert.equal(lapAt(laps, 600 * 1000), null)
})

check('only radio that has arrived is visible', () => {
  assert.deepEqual(clipsUpTo(clips, 1100 * 1000).map((c) => c.clip_id), ['grid', 'l1'])
})

check('visible radio is ordered oldest first — Replay depends on it', () => {
  const shuffled = [clips[2], clips[0], clips[1]]
  assert.deepEqual(clipsUpTo(shuffled, 1300 * 1000).map((c) => c.clip_id), ['grid', 'l1', 'l3'])
})

console.log('\narrivals and pause-on-alert')

check('an arrival inside the step is detected', () => {
  assert.deepEqual(
    arrivalsBetween(clips, 1000 * 1000, 1100 * 1000).map((c) => c.clip_id), ['l1'])
})

check('the boundary is half-open, so one step cannot fire the same clip twice', () => {
  assert.deepEqual(arrivalsBetween(clips, 1050 * 1000, 1100 * 1000), [])
})

check('replaying the same span re-fires it — scrubbing back must re-arm', () => {
  const first = arrivalsBetween(clips, 1000 * 1000, 1100 * 1000)
  const again = arrivalsBetween(clips, 1000 * 1000, 1100 * 1000)
  assert.deepEqual(first, again)
  assert.equal(again.length, 1)
})

check('a zero-width step yields nothing', () => {
  assert.deepEqual(arrivalsBetween(clips, 1100 * 1000, 1100 * 1000), [])
})

console.log('\nwhat deserves to stop the replay')

check('a high-arousal scored clip stops it', () => {
  assert.equal(isAlerting(clips[1]), true)
})

check('CALM does not stop it', () => {
  assert.equal(isAlerting(clips[0]), false)
})

check('UNCERTAIN never stops it, however extreme the number', () => {
  // -2.0 arousal would pass the magnitude test. The fusion layer could not read this
  // clip, so stopping the demo on it would be stopping on nothing.
  assert.equal(isAlerting(clips[2]), false)
})

check('a missing clip is not an alert', () => {
  assert.equal(isAlerting(null), false)
})

console.log('\nrace clock')

check('elapsed reads as mm:ss from the session start', () => {
  assert.equal(elapsed(1000 * 1000 + 125_000, 1000 * 1000), '02:05')
})

check('elapsed never goes negative when scrubbed to the very start', () => {
  assert.equal(elapsed(0, 1000 * 1000), '00:00')
})

console.log('\nconstants shared with the Python fusion layer')

// The counterfactual panel needs the arousal band to answer "what would flip this".
// That constant now exists in two languages, which is exactly how two sources of truth
// start. Rather than port the fusion layer to JS, assert the two literals agree — the
// cheapest possible guard against the one thing that can silently drift.
check('AROUSAL_THRESHOLD matches backend/fusion.py', () => {
  const js = readFileSync(new URL('../src/components/Contributions.jsx', import.meta.url), 'utf8')
  const py = readFileSync(new URL('../../backend/fusion.py', import.meta.url), 'utf8')
  const jsValue = js.match(/const AROUSAL_THRESHOLD = ([\d.]+)/)?.[1]
  const pyValue = py.match(/^AROUSAL_THRESHOLD = ([\d.]+)/m)?.[1]
  assert.ok(jsValue, 'no AROUSAL_THRESHOLD in Contributions.jsx')
  assert.ok(pyValue, 'no AROUSAL_THRESHOLD in fusion.py')
  assert.equal(Number(jsValue), Number(pyValue))
})

console.log('\nStory Mode anchors')

// Each beat names the panel it argues from. If a panel id is renamed the beat does not
// throw — it silently stops scrolling, and the tour goes back to citing evidence that is
// off screen, which is the exact failure this was built to fix. Assert the two agree.
// Not async: `check` calls fn() inside try/catch, so a rejected promise from an async
// callback is swallowed and the check passes no matter what it asserts.
check('every STORY focus matches a Panel id in App.jsx', () => {
  const app = readFileSync(new URL('../src/App.jsx', import.meta.url), 'utf8')
  const witnesses = readFileSync(new URL('../src/components/Witnesses.jsx', import.meta.url), 'utf8')
  const ids = new Set([
    ...[...app.matchAll(/<Panel[^>]*\bid="([\w-]+)"/g)].map((m) => m[1]),
    // Not a Panel — beat 2 scrolls to the independent-channels row inside Driver state.
    ...[...witnesses.matchAll(/id="panel-([\w-]+)"/g)].map((m) => m[1]),
  ])
  const story = readFileSync(new URL('../src/lib/story.js', import.meta.url), 'utf8')
  const focuses = [...story.matchAll(/focus: '([\w-]+)'/g)].map((m) => m[1])
  assert.ok(focuses.length, 'no focus fields in story.js')
  for (const focus of focuses) {
    assert.ok(ids.has(focus), `STORY focus "${focus}" has no matching panel id (have: ${[...ids].join(', ')})`)
  }
})

console.log('\ndeep links')

const { readDeepLink } = await import('../src/lib/route.js')
const atHash = (hash) => {
  globalThis.window = { location: { hash } }
  return readDeepLink()
}

check('a full link carries session and clip', () => {
  assert.deepEqual(atHash('#/s/2024_Hungarian_Grand_Prix__LANNOR01/c/abc_123'), {
    sessionId: '2024_Hungarian_Grand_Prix__LANNOR01',
    clipId: 'abc_123',
  })
})

check('a session-only link carries no clip', () => {
  assert.deepEqual(atHash('#/s/2023_Monaco_Grand_Prix__GEORUS01'), {
    sessionId: '2023_Monaco_Grand_Prix__GEORUS01',
    clipId: null,
  })
})

// A hand-edited or stale link must fall back to the default session rather than render an
// empty dashboard, so it has to parse to nulls and not to garbage.
check('the methodology route is not read as a deep link', () => {
  assert.deepEqual(atHash('#/methodology'), { sessionId: null, clipId: null })
})

check('an empty hash is not read as a deep link', () => {
  assert.deepEqual(atHash(''), { sessionId: null, clipId: null })
})

console.log(`\n${PASSED.length} passed, ${FAILED.length} failed`)
if (FAILED.length) process.exit(1)
