import { test } from 'node:test'
import assert from 'node:assert/strict'
import { selectedWord } from './lookup.js'

test('a single word', () => {
  assert.equal(selectedWord('bāgs'), 'bāgs')
  assert.equal(selectedWord(' Mairalaukas: '), 'Mairalaukas')
  assert.equal(selectedWord('“sāwāl”,\n'), 'sāwāl')
  assert.equal(selectedWord('ne-gnāmi'), 'ne-gnāmi')
  assert.equal(selectedWord('ba\u0304gs'), 'bāgs')
  assert.equal(selectedWord('bā\u00adgs'), 'bāgs')
})

test('anything else', () => {
  for (const text of ['', ' ', null, '12', '1843', 'H2O', 'C17', 'en kentei', 'en\nkentei', '…', '🍎', 'a/b', 'a.example', 'a--b', 'x=y', 'a'.repeat(121)]) {
    assert.equal(selectedWord(text), '', String(text))
  }
})
