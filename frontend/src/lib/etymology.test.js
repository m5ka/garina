import { test } from 'node:test'
import assert from 'node:assert/strict'
import { entryMatches, unmentionedLinks } from './etymology.js'

const banus = { id: 1, headword: 'banus', forms: [] }
const nas = { id: 2, headword: '-nas', forms: ['-as', '-inas'] }
const as = { id: 3, headword: '-as', forms: [] }

const read = (text, links) => {
  const matches = entryMatches(text, links)
  return {
    inline: matches.map((m) => [text.slice(m.start, m.end), m.link.id, m.form]),
    after: unmentionedLinks(text, links, matches).map((l) => l.id),
  }
}

test('other forms link in the text', () => {
  assert.deepEqual(read('banus + -as', [banus, nas]), { inline: [['banus', 1, false], ['-as', 2, true]], after: [] })
  assert.deepEqual(read('banus + -[i]nas', [banus, nas]).inline[1], ['-[i]nas', 2, true])
})

test('a headword wins over another entry’s form', () => {
  assert.deepEqual(read('banus + -as', [nas, as, banus]), { inline: [['banus', 1, false], ['-as', 3, false]], after: [2] })
})

test('entries that are not in the text are listed after it', () => {
  assert.deepEqual(read('banus + -tis', [banus, nas]), { inline: [['banus', 1, false]], after: [2] })
  assert.deepEqual(read('talas', [nas]), { inline: [], after: [2] }) // only part of a word
  assert.deepEqual(read('banus', []), { inline: [], after: [] })
})
