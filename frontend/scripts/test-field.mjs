/**
 * Tests for the field sampler. No framework — plain asserts, matching test-replay.mjs.
 * Run with `node frontend/scripts/test-field.mjs`.
 *
 * Every failure mode here is silent. A car drawn during a pit stop looks like a car. An
 * off-by-one frame index looks like a car in the wrong corner. A radio pulse that does not
 * scale with replay speed is four milliseconds long at 600x and simply never appears.
 * None of them throw.
 */

import assert from 'node:assert/strict'
import { positionsAt, activeRadio } from '../src/lib/field.js'

const PASSED = []
const FAILED = []

function check(name, fn) {
  try {
    fn()
    PASSED.push(name)
    console.log(`  ok   ${name}`)
  } catch (error) {
    FAILED.push(name)
    console.log(`  FAIL ${name}: ${error.message}`)
  }
}

// Two drivers, four frames at 2 Hz starting at epoch 1000000.
// Driver 1 is on track throughout. Driver 2 is null in frames 1 and 2 — a pit stop.
const NULL = -32768
const field = {
  drivers: [
    { driver_number: 1, acronym: 'AAA', analysed: true },
    { driver_number: 2, acronym: 'BBB', analysed: false },
  ],
  frames: 4,
  hz: 2,
  t0_epoch: 1000000,
  scale: 2,
  origin: [100, 200],
  null_sentinel: NULL,
  buf: new Int16Array([
    // f0:  d1(0,0)     d2(10,10)
    0, 0, 10, 10,
    // f1:  d1(100,0)   d2(null)
    100, 0, NULL, NULL,
    // f2:  d1(200,0)   d2(null)
    200, 0, NULL, NULL,
    // f3:  d1(300,0)   d2(30,30)
    300, 0, 30, 30,
  ]),
}

check('exact frame hit decodes scale and origin', () => {
  const at = positionsAt(field, 1000000)
  assert.equal(at.length, 2)
  assert.equal(at[0].x, 100) // 0 * 2 + 100
  assert.equal(at[0].y, 200) // 0 * 2 + 200
  assert.equal(at[1].x, 120) // 10 * 2 + 100
})

check('midpoint interpolates linearly', () => {
  // 0.25 s into a 0.5 s frame = halfway between frame 0 and frame 1.
  const at = positionsAt(field, 1000000 + 250)
  assert.equal(at[0].x, 200) // ((0 + 100) / 2) * 2 + 100
})

check('null on either side hides the car', () => {
  const at = positionsAt(field, 1000000 + 500) // frame 1
  assert.equal(at[1].visible, false)
  assert.equal(at[1].x, undefined)
  // and the frame BEFORE the null, where interpolation would reach into it
  const before = positionsAt(field, 1000000 + 250)
  assert.equal(before[1].visible, false)
})

check('a car on track stays visible across its neighbour gap', () => {
  const at = positionsAt(field, 1000000 + 500)
  assert.equal(at[0].visible, true)
})

check('the car reappears after the gap', () => {
  const at = positionsAt(field, 1000000 + 1500) // frame 3
  assert.equal(at[1].visible, true)
  assert.equal(at[1].x, 160) // 30 * 2 + 100
})

check('before the window returns empty', () => {
  assert.deepEqual(positionsAt(field, 999000), [])
})

check('after the window returns empty', () => {
  assert.deepEqual(positionsAt(field, 1000000 + 10000), [])
})

check('a non-finite instant returns empty rather than NaN positions', () => {
  assert.deepEqual(positionsAt(field, NaN), [])
})

check('a missing field returns empty rather than throwing', () => {
  assert.deepEqual(positionsAt(null, 1000000), [])
})

check('radio hold scales with replay speed', () => {
  const events = [{ at: 5000 }]
  // At 1x, 2.5 s of session time. At 60x, 150 s of session time — the same 2.5 s on
  // screen. Without the scaling the pulse is invisible at demo speed.
  assert.equal(activeRadio(events, 6000, 1).length, 1)
  assert.equal(activeRadio(events, 9000, 1).length, 0)
  assert.equal(activeRadio(events, 9000, 60).length, 1)
})

check('a radio event in the future is not lit', () => {
  assert.equal(activeRadio([{ at: 9000 }], 5000, 60).length, 0)
})

console.log(`\n${PASSED.length} passed, ${FAILED.length} failed`)
if (FAILED.length) process.exit(1)
