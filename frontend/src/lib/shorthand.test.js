import assert from 'node:assert/strict'
import { test } from 'node:test'
import { filterGroups } from './columns.js'
import { searchedText, shorthands, suggestions, typedFilter } from './shorthand.js'

const meta = {
  pos: [{ value: 'adverb', label: 'adverb' }, { value: 'noun', label: 'noun' }, { value: 'verb', label: 'verb' }],
  genders: [], transitivities: [], stems: [], labels: [{ name: 'poetic' }],
  tags: [{ id: 1, name: 'fish', emoji: '🐟', gloss_count: 3 }, { id: 2, name: 'body parts', emoji: '🦵', gloss_count: 9 }],
  periods: [{ slug: 'neo', name: 'Neo-Oderian', emoji: '🌆' }],
  languages: [{ id: 5, name: 'Koiné Greek', entry_count: 2 }],
  roots: [{ id: 7, form: '*h₂wes-', meaning: 'dwell', count: 1 }],
  varieties: [{ slug: 'north', name: 'Northern' }],
}
const groups = filterGroups(meta, { editor: true })
const known = shorthands(groups)
const typed = (text) => typedFilter(text, text.length, known)
const suggest = (text, more = {}) => suggestions(typed(text), { known, groups, query: {}, ...more })
const labels = (text, more) => suggest(text, more).map((o) => o.label)

test('every filter of the panel but the dates can be typed', () => {
  const typable = shorthands(groups, { variety: 'north' }).flatMap((k) => (k.checks ? k.checks.map((c) => c.param) : [k.section.param]))
  const all = groups.flatMap((g) => g.sections).filter((s) => s.type !== 'daterange').map((s) => s.param)
  assert.deepEqual(typable.sort(), all.sort())
  const names = known.flatMap((k) => [k.name, ...k.also])
  assert.equal(new Set(names).size, names.length)
})

test('a filter is recognised before the caret', () => {
  assert.equal(typed('river'), null)
  assert.equal(typed('foo:bar'), null)
  assert.equal(typed('mytopic:x'), null)
  assert.equal(typed('Topic:Bo').of.name, 'topic')
  assert.equal(typed('tag: body pa').value, 'body pa')
  assert.equal(typed('topic:fish pos:n').of.name, 'pos')
  assert.equal(typed(':to').of, null)
  assert.equal(typed(': to be'), null)
  const { value, end } = typedFilter('pos:no river', 6, known)
  assert.deepEqual([value, end], ['no', 6])
})

test('what is typed of a filter is not searched for', () => {
  const searched = (text, caret = text.length) => searchedText(text, typedFilter(text, caret, known), known)
  assert.equal(searched('river'), 'river')
  assert.equal(searched('river topic:bo'), 'river')
  assert.equal(searched('pos:no river', 6), 'river')
  assert.equal(searched('river topic:fish pos:n'), 'river')
  assert.equal(searched(':to'), '')
})

test('suggests names after a colon', () => {
  assert.deepEqual(labels(':to'), ['topic:'])
  assert.deepEqual(labels(':ta'), ['topic:'])
  assert.equal(labels(':').length, known.length)
})

test('suggests values, the best match first', () => {
  assert.deepEqual(labels('pos:verb'), ['verb', 'adverb'])
  assert.deepEqual(labels('topic:FI'), ['🐟 fish'])
  assert.deepEqual(labels('from:koine'), ['Koiné Greek'])
  assert.deepEqual(labels('root:*h2w'), ['*h₂wes- ‘dwell’'])
  assert.deepEqual(labels('topic:xyz'), [])
  assert.deepEqual(labels('topic:?'), [])
  assert.deepEqual(labels('starts:'), [])
  assert.deepEqual(labels('starts:kal'), ['starts with “kal”'])
})

test('what is picked filters', () => {
  assert.deepEqual(suggest('pos:verb', { query: { pos: 'noun' } })[0].patch, { pos: 'noun,verb' })
  assert.deepEqual(suggest('pos:noun', { query: { pos: 'noun' } })[0].patch, { pos: 'noun' })
  assert.deepEqual(suggest('period:neo', { query: { period: 'x' } })[0].patch, { period: 'neo' })
  assert.deepEqual(suggest('has:ex')[0].patch, { examples: '1' })
  assert.deepEqual(suggest('formed:tis', { entries: [{ value: 12, label: '-tis' }] })[0].patch, { formed_with: '12' })
})
