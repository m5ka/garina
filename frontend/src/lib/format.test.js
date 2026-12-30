import { test } from 'node:test'
import assert from 'node:assert/strict'
import { glossParts } from './format.js'

// grammar abbreviations shown between | and |
const shown = (text) => glossParts(text).map((p) => (p.grammar ? `|${p.text}|` : p.text)).join('')

test('capitalised words in brackets are grammar', () => {
  assert.equal(shown('for, intended for [+ACC]'), 'for, intended for [+|ACC|]')
  assert.equal(shown('[+GEN; ufa +DAT] of'), '[+|GEN|; ufa +|DAT|] of')
  assert.equal(shown('[+GEN.PL] [+ PRES.PTC]'), '[+|GEN.PL|] [+ |PRES.PTC|]')
  assert.equal(shown('[+ GEN(.PL)]'), '[+ |GEN|(.|PL|)]')
  assert.equal(shown('[+3SG]'), '[+|3SG|]')
})

test('anything else is plain text', () => {
  for (const text of ['', 'BC, the USA', '[a river]', '[x]', '[I]', '[ēn/anā/ed +]', '[McDONALD]', '[+DAT', 'DAT]']) {
    assert.equal(shown(text), text)
  }
  assert.deepEqual(glossParts(undefined), [])
})
