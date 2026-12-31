import test from 'node:test'
import assert from 'node:assert/strict'
import { addToGroup, addWord, convertGroup, joinGroup, leaveGroup, makeGroup, removeFromGroup, sharedMeaning, wordOptions } from './wordGroups.js'

const link = (id, headword, gloss = 'window') => ({ id, headword, homonym: null, gloss })
const [a, b, c, d] = [link(1, 'a'), link(2, 'b', '🪟 Window.'), link(3, 'c'), link(4, 'd', 'eye')]
const blank = (...synonyms) => ({ headword: 'x', synonyms, synonym_groups: [], see_also_entries: [], see_also_groups: [] })
const ids = (links) => links.map((l) => l.id)

test('joining a group takes the place of single links, and leaving it puts them back', () => {
  const form = blank(b, d)
  assert.equal(joinGroup(form, 'synonym', { id: 7, meaning: 'window', entries: [a, b, link(9, 'x')] }, 9), true)
  assert.equal(joinGroup(form, 'synonym', { id: 7, meaning: 'window', entries: [a, b] }, 9), false)
  assert.deepEqual([ids(form.synonyms), ids(form.synonym_groups[0].entries)], [[4], [1, 2]])
  assert.equal(addWord(form, 'synonym', a), false) // in the group already
  leaveGroup(form, 'synonym', form.synonym_groups[0])
  assert.deepEqual([ids(form.synonyms), form.synonym_groups], [[4, 2], []])
})

test('a homonym in a group keeps its own link', () => {
  const form = blank(link(5, 'x'))
  joinGroup(form, 'synonym', { id: 7, meaning: '', entries: [a, link(5, 'x')] })
  assert.deepEqual(ids(form.synonyms), [5])
})

test('making a group, changing it and taking it apart', () => {
  const form = blank(a, b, d)
  makeGroup(form, 'synonym', [a, b], 'window')
  const [group] = form.synonym_groups
  assert.deepEqual([group.id, group.added, ids(form.synonyms)], [null, [1, 2], [4]])
  addToGroup(form, 'synonym', group, c)
  removeFromGroup(form, 'synonym', group, a) // was a synonym before: is one again
  assert.deepEqual([group.added, ids(form.synonyms)], [[2, 3], [4, 1]])
  leaveGroup(form, 'synonym', group)
  assert.deepEqual(ids(form.synonyms), [4, 1, 2, 3])
})

test('the meaning most words share', () => {
  assert.equal(sharedMeaning([a, b, d], ['eye', 'Window.']), 'Window')
  assert.equal(sharedMeaning([d], ['leaf']), '')
})

test('search results: groups, then the words, divided from them', () => {
  const g1 = { id: 7, meaning: 'window', entries: [a, b, c] }
  const g2 = { id: 8, meaning: 'eye', entries: [d] }
  const found = { entries: [b, link(9, 'x'), c], groups: [g1, g2] }
  const options = (form) => wordOptions(found, form, 'synonym', 9).map((o) => [o.value, o.label, !!o.divided])
  assert.deepEqual(options(blank()), [['group:7', 'b, a, c', false], ['group:8', 'd', false], [2, 'b', true], [3, 'c', false]])
  // a word that is linked already can still bring its group
  assert.deepEqual(options(blank(b)).map((o) => o[0]), ['group:7', 'group:8', 3])
  // no groups to join, nothing to divide
  const form = blank()
  joinGroup(form, 'synonym', g2)
  assert.deepEqual(wordOptions({ entries: [b], groups: [g2] }, form, 'synonym', 9).map((o) => !!o.divided), [false])
})

test('“See also” is kept apart from the synonyms', () => {
  const form = blank(a)
  assert.equal(addWord(form, 'see_also', a), true)
  joinGroup(form, 'see_also', { id: 7, meaning: 'names', entries: [a, b] })
  assert.deepEqual([ids(form.synonyms), ids(form.see_also_entries), form.synonym_groups], [[1], [], []])
  leaveGroup(form, 'see_also', form.see_also_groups[0])
  assert.deepEqual([ids(form.synonyms), ids(form.see_also_entries)], [[1], [1]])
})

test('converting a group, and back', () => {
  const g1 = { id: 7, meaning: 'names', entries: [a, b] }
  const form = blank(d)
  joinGroup(form, 'synonym', g1)
  form.see_also_entries = [b, c]
  convertGroup(form, 'synonym', form.synonym_groups[0])
  assert.deepEqual([form.synonym_groups, form.see_also_groups.map((g) => g.id)], [[], [7]])
  assert.deepEqual([ids(form.synonyms), ids(form.see_also_entries)], [[4], [3]]) // b is in the group
  // the server still finds it as a synonym group, but the entry is in it
  assert.equal(joinGroup(form, 'synonym', g1), false)
  assert.deepEqual(wordOptions({ entries: [], groups: [g1] }, form, 'synonym', 9), [])
  convertGroup(form, 'see_also', form.see_also_groups[0])
  assert.deepEqual([form.synonym_groups.map((g) => g.id), form.see_also_groups], [[7], []])
})
