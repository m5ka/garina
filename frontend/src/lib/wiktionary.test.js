import { test } from 'node:test'
import assert from 'node:assert/strict'
import { safeUrl, titleName, wiktionaryUrl } from './wiktionary.js'

// Keep in step with backend/dictionary/tests.py (WiktionaryLinkTests): the server builds the
// links shown on entry pages, this copy previews them in the editor.
test('wiktionary links', () => {
  assert.equal(wiktionaryUrl('Proto-Celtic', '*abūl'), 'https://en.wiktionary.org/wiki/Reconstruction:Proto-Celtic/ab%C5%ABl')
  assert.equal(wiktionaryUrl('welsh', 'afal'), 'https://en.wiktionary.org/wiki/afal#Welsh')
  assert.equal(wiktionaryUrl('old norse', 'epli'), 'https://en.wiktionary.org/wiki/epli#Old_Norse')
  assert.equal(wiktionaryUrl('proto-germanic', 'aplaz'), 'https://en.wiktionary.org/wiki/Reconstruction:Proto-Germanic/aplaz')
  assert.equal(wiktionaryUrl({ name: 'lat', link_name: 'Latin', strip_marks: true }, 'mālum'), 'https://en.wiktionary.org/wiki/malum#Latin')
  assert.equal(wiktionaryUrl('english', 'apple tree'), 'https://en.wiktionary.org/wiki/apple_tree#English')
  assert.equal(titleName('ancient greek'), 'Ancient Greek')
  assert.equal(wiktionaryUrl('russian', 'сове́т'), 'https://en.wiktionary.org/wiki/%D1%81%D0%BE%D0%B2%D0%B5%D1%82#Russian')
  assert.equal(wiktionaryUrl('arabic', 'الْكُحْل'), `https://en.wiktionary.org/wiki/${encodeURIComponent('الكحل')}#Arabic`)
  assert.equal(wiktionaryUrl('substrate', 'dléwkus'), '')
  assert.equal(wiktionaryUrl({ name: 'substrate', link_name: '' }, 'dléwkus'), '')
  assert.equal(safeUrl('javascript:alert(1)'), '')
  assert.equal(safeUrl(' https://example.org/x '), 'https://example.org/x')
})
