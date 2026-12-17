import { test } from 'node:test'
import assert from 'node:assert/strict'
import { toRasnas } from './rasnas.js'

test('basic letters and long vowels', () => {
  assert.equal(toRasnas('weidas'), '𐌖𐌄𐌉𐌃𐌀𐌔')
  assert.equal(toRasnas('kādas'), '𐌊𐌀:𐌃𐌀𐌔')
  assert.equal(toRasnas('jugam'), '𐌉𐌖𐌗𐌀𐌌')
  assert.equal(toRasnas('fatār'), '𐌘𐌀𐌕𐌀:𐌓')
  assert.equal(toRasnas('-qe'), '-𐌒𐌄')
})
