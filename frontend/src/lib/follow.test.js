import test from 'node:test'
import assert from 'node:assert/strict'
import { across, followTo, levelAt } from './follow.js'

const points = [{ from: 0, to: 0 }, { from: 100, to: 300 }, { from: 100, to: 320 }, { from: 200, to: 340 }]

test('a height between two points is as far along in the preview', () => {
  assert.equal(across(points, 50), 150)
  assert.equal(across(points, 150), 330)
  assert.equal(across(points, -10), 0)
  assert.equal(across(points, 500), 340)
})

test('the level goes from the top of the view to its bottom', () => {
  const seen = { top: 100, bottom: 500 }
  assert.equal(levelAt({ top: 100, bottom: 5000 }, seen), 100)
  assert.equal(levelAt({ top: -2000, bottom: 3000 }, seen), 300)
  assert.equal(levelAt({ top: -4000, bottom: 500 }, seen), 500)
  assert.equal(levelAt({ top: 100, bottom: 400 }, { top: 100, bottom: 400 }), 100) // all of it is seen
})

test('the preview reaches both ends and keeps level between them', () => {
  const pane = { top: 100, bottom: 500 }
  const at = (scrolled, cursor) => followTo({
    points: [{ from: 100 - scrolled, to: 0 }, { from: 4100 - scrolled, to: 8000 }],
    text: { top: 100 - scrolled, bottom: 4100 - scrolled }, seen: pane, pane, cursor,
  })
  assert.equal(at(0), 0)
  assert.equal(at(1800), 3800) // the middle of the text (2000) is at the middle of both
  assert.equal(at(3600), 7600)
  assert.equal(at(1800, 480), 4024) // further down, to show what the cursor is in
})
