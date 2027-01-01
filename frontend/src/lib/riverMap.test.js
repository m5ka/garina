import assert from 'node:assert/strict'
import { test } from 'node:test'
import { FAMILIES, PEOPLES, WATERS, part, rounded } from './riverMap.js'
import { BOUNDS, COAST, RIVERS } from './riverMapData.js'

test('lines run straight or at 45 degrees', () => {
  const check = (points, what) => points.slice(1).forEach(([x, y], i) => {
    const [dx, dy] = [Math.abs(x - points[i][0]), Math.abs(y - points[i][1])]
    assert.ok(Math.min(dx, dy) < 0.02 || Math.abs(dx - dy) < 0.02, `${what}: ${points[i]} to ${x},${y}`)
  })
  COAST.forEach((ring, i) => check([...ring, ring[0]], `coast ${i}`))
  Object.entries(RIVERS).forEach(([name, points]) => check(points, name))
})

test('corners are rounded, but not past the middle of a line', () => {
  assert.equal(rounded([[0, 0], [10, 0], [10, 2]], 3), 'M0 0L9 0Q10 0 10 1L10 2')
  assert.equal(rounded([[0, 0], [10, 0], [10, 10]], 3, true).match(/Q/g).length, 3)
})

test('the map can be dragged as far as it is drawn', () => {
  const [left, top, right, bottom] = BOUNDS
  assert.deepEqual(part([62, 27], 124, 54), { x: 0, y: 0, width: 124, height: 54 })
  assert.deepEqual(part([-500, -500], 50, 54), { x: left, y: top, width: 50, height: 54 })
  assert.deepEqual(part([500, 500], 50, 54), { x: right - 50, y: bottom - 54, width: 50, height: 54 })
  assert.equal(part([500, 27], 900, 54).x, (left + right - 900) / 2) // wider than all of it: in the middle
  // the land that goes on past the bounds is cut off out of sight
  const xs = COAST.flat().map(([x]) => x)
  assert.ok(Math.min(...xs) < left && Math.max(...xs) > right)
})

test('names are on the map, once each', () => {
  const all = [...WATERS, ...PEOPLES]
  assert.equal(new Set(all.map((p) => p.name)).size, all.length) // they may share an entry, as the Ebro and the Celtiberians do
  for (const id of Object.keys(RIVERS)) assert.ok(WATERS.some((w) => w.river === id), `${id} has no name`)
  const [left, top, right, bottom] = BOUNDS
  for (const p of all) assert.ok(p.x > left && p.x < right && p.y > top && p.y < bottom, p.word)
  for (const f of FAMILIES) assert.ok(PEOPLES.some((p) => p.families.includes(f.id)), f.id)
  for (const p of PEOPLES) assert.ok([1, 2, 3].includes(p.size) && p.families.every((id) => FAMILIES.some((f) => f.id === id)), p.word)
})
