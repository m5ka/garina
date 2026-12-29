import { test } from 'node:test'
import assert from 'node:assert/strict'
import { pageNumber, spreadAt, turn } from './spreads.js'

test('spreads', () => {
  assert.deepEqual([1, 2, 3, 4, 5, 6].map((p) => spreadAt(p, 6, true)), [[1], [2, 3], [2, 3], [4, 5], [4, 5], [6]])
  assert.deepEqual(spreadAt(3, 6, false), [3])
})

test('turning pages reaches each spread once, both ways', () => {
  for (const two of [true, false]) {
    for (const count of [1, 2, 3, 6, 7]) {
      const seen = []
      let page = 1
      for (; ;) { seen.push(...spreadAt(page, count, two)); const next = turn(page, count, two, 1); if (!next) break; page = next }
      assert.deepEqual(seen, Array.from({ length: count }, (_, i) => i + 1))
      let steps = 1
      for (let p = page; (p = turn(p, count, two, -1)); steps++) page = p
      assert.equal(page, 1)
    }
  }
})

test('page numbers as typed', () => {
  assert.deepEqual(['3', '99', '0', '-2', 'x', '', undefined, '2.7'].map((t) => pageNumber(t, 40)), [3, 40, 1, 1, 1, 1, 1, 2])
})
