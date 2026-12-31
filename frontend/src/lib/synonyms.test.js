import test from 'node:test'
import assert from 'node:assert/strict'
import { addSynonym, addToGroup, joinGroup, leaveGroup, makeGroup, removeFromGroup, sharedMeaning, synonymOptions } from './synonyms.js'

const link = (id, headword, gloss = 'window') => ({ id, headword, homonym: null, gloss })
const [a, b, c, d] = [link(1, 'a'), link(2, 'b', '🪟 Window.'), link(3, 'c'), link(4, 'd', 'eye')]
const blank = (...synonyms) => ({ headword: 'x', synonyms, synonym_groups: [] })
const ids = (links) => links.map((l) => l.id)

test('joining a group takes the place of single links, and leaving it puts them back', () => {
  const form = blank(b, d)
  assert.equal(joinGroup(form, { id: 7, meaning: 'window', entries: [a, b, link(9, 'x')] }, 9), true)
  assert.equal(joinGroup(form, { id: 7, meaning: 'window', entries: [a, b] }, 9), false)
  assert.deepEqual([ids(form.synonyms), ids(form.synonym_groups[0].entries)], [[4], [1, 2]])
  assert.equal(addSynonym(form, a), false) // in the group already
  leaveGroup(form, form.synonym_groups[0])
  assert.deepEqual([ids(form.synonyms), form.synonym_groups], [[4, 2], []])
})

test('a homonym in a group keeps its own link', () => {
  const form = blank(link(5, 'x'))
  joinGroup(form, { id: 7, meaning: '', entries: [a, link(5, 'x')] })
  assert.deepEqual(ids(form.synonyms), [5])
})

test('making a group, changing it and taking it apart', () => {
  const form = blank(a, b, d)
  makeGroup(form, [a, b], 'window')
  const [group] = form.synonym_groups
  assert.deepEqual([group.id, group.added, ids(form.synonyms)], [null, [1, 2], [4]])
  addToGroup(form, group, c)
  removeFromGroup(form, group, a) // was a synonym before: is one again
  assert.deepEqual([group.added, ids(form.synonyms)], [[2, 3], [4, 1]])
  leaveGroup(form, group)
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
  const options = (form) => synonymOptions(found, form, 9).map((o) => [o.value, o.label, !!o.divided])
  assert.deepEqual(options(blank()), [['group:7', 'b, a, c', false], ['group:8', 'd', false], [2, 'b', true], [3, 'c', false]])
  // a word that is linked already can still bring its group
  assert.deepEqual(options(blank(b)).map((o) => o[0]), ['group:7', 'group:8', 3])
  // no groups to join, nothing to divide
  const form = blank()
  joinGroup(form, g2)
  assert.deepEqual(synonymOptions({ entries: [b], groups: [g2] }, form, 9).map((o) => !!o.divided), [false])
})
