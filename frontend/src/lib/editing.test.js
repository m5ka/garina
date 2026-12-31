import test from 'node:test'
import assert from 'node:assert/strict'
import { allGlosses, blankEntry, newCitation, newCognate, newGloss, newPos, newSeeAlso, newVarietyForms, openInvalid, spanText, toForm, toPayload, validate } from './editing.js'

const periods = [{ slug: 'classical', name: 'Classical' }, { slug: 'neo', name: 'Neo-Oderian' }]
const gloss = (text, subsenses = []) => ({
  id: 1, emoji: '', text, labels: [], note: '', origin: '', first_period: 'classical', last_period: null,
  tags: [], date_added: null, examples: [], pictures: [], subsenses,
})
const entry = (glosses) => ({
  kind: 'word', headword: 'abāl', forms: [], etymology: '', etymology_links: [], borrowings: [], notes: '',
  date_added: null, needs_review: false, review_note: '', updated_at: '',
  parts_of_speech: [{ id: 1, pos: 'noun', gender: '', transitivity: '', stem: '', inflection_notes: '', glosses }],
})

test('when a meaning was in use, in words', () => {
  assert.equal(spanText('classical', null, periods), 'Classical → today')
  assert.equal(spanText('classical', 'neo', periods), 'Classical → Neo-Oderian')
  assert.equal(spanText('neo', 'neo', periods), 'Neo-Oderian only')
})

test('a word’s only meaning starts open, several start closed', () => {
  assert.deepEqual(allGlosses(toForm(entry([gloss('apple')]))).map((g) => g._open), [true])
  assert.deepEqual(allGlosses(toForm(entry([gloss('apple', [gloss('crab')])]))).map((g) => g._open), [false, false])
})

test('optional fields show when filled in', () => {
  const [g] = allGlosses(toForm(entry([{ ...gloss('apple'), note: 'often plural' }])))
  assert.deepEqual(g._show, { note: true, origin: false, date: false })
})

test('lines with something missing are opened, the others left alone', () => {
  const form = blankEntry()
  const fine = Object.assign(newGloss(), { text: 'apple', _open: false })
  const empty = Object.assign(newGloss(), { _open: false })
  fine.subsenses.push(empty)
  form.parts_of_speech = [{ ...newPos(), glosses: [fine] }]
  form.cognates = [Object.assign(newCognate(), { form: 'afal', _open: false })]
  form.see_also = [Object.assign(newSeeAlso(null, 'nonsense'), { _open: false }), Object.assign(newSeeAlso(null, 'https://a.org'), { _open: false })]
  openInvalid(form)
  assert.deepEqual([fine._open, empty._open, form.cognates[0]._open], [false, true, true])
  assert.deepEqual(form.see_also.map((l) => l._open), [true, false])
})

test('forms in varieties, back and forth; a variety without any is left out', () => {
  const saved = { ...entry([gloss('apple')]), variety_forms: [{ variety_id: 3, variety: 'Eastern', slug: 'eastern', forms: ['obal', '-{t,d}am'] }] }
  const form = toForm(saved)
  assert.equal(form.variety_forms[0].forms, 'obal, -{t,d}am')
  form.variety_forms.push(newVarietyForms({ id: 4, name: 'Western' }, ' , '))
  const meta = { gendered_pos: [], verbal_pos: [], stemmed_pos: [] }
  assert.deepEqual(toPayload(form, meta).variety_forms, [{ variety_id: 3, forms: ['obal', '-{t,d}am'] }])
})

test('the varieties of a word and of a meaning are sent back as their ids', () => {
  const [west, east] = [{ id: 3, slug: 'western', name: 'Western' }, { id: 4, slug: 'eastern', name: 'Eastern' }]
  const form = toForm({ ...entry([{ ...gloss('apple', [gloss('crab')]), varieties: [east] }]), varieties: [west] })
  const sent = toPayload(form, { gendered_pos: [], verbal_pos: [], stemmed_pos: [] })
  assert.deepEqual(sent.variety_ids, [3])
  assert.deepEqual(sent.parts_of_speech[0].glosses[0].variety_ids, [4])
  assert.deepEqual(sent.parts_of_speech[0].glosses[0].subsenses[0].variety_ids, [])
})

test('recordings, back and forth: sent as their numbers, none as null', () => {
  const recording = (id) => ({ id, url: `/api/recording-files/${id}.mp3`, duration: 900 })
  const g = { ...gloss('apple'), examples: [{ id: 1, text: 'raudas abāl', translation: '', note: '', recording: recording(2) }],
    citations: [{ ...newCitation(), id: 3, text: 'abāl esti', source: 'Stele', recording: recording(4) }] }
  const form = toForm({ ...entry([g]), recording: recording(1) })
  assert.equal(form.recording.said, 'abāl')
  form.parts_of_speech[0].glosses[0].citations[0].recording = null
  const sent = toPayload(form, { gendered_pos: [], verbal_pos: [], stemmed_pos: [] })
  const [m] = sent.parts_of_speech[0].glosses
  assert.deepEqual([sent.recording_id, m.examples[0].recording_id, m.citations[0].recording_id], [1, 2, null])
})

test('citations, back and forth; an empty one is left out, an incomplete one pointed out', () => {
  const cited = { id: 5, text: 'abāl esti', translation: 'it is an apple', date: 'c. 150 BC', author: '', source: 'Orchard stele', locator: 'line 2', url: '', note: '' }
  const form = toForm(entry([{ ...gloss('apple', [gloss('crab')]), citations: [cited] }]))
  const [g] = allGlosses(form)
  g.citations.push(newCitation())
  const sent = toPayload(form, { gendered_pos: [], verbal_pos: [], stemmed_pos: [] }).parts_of_speech[0].glosses[0]
  assert.deepEqual([sent.citations, sent.subsenses[0].citations], [[{ ...cited, recording_id: null }], []])
  assert.equal(validate(form), '')
  openInvalid(form)
  assert.equal(g._open, false)

  g.citations[1].text = 'abāl'
  assert.match(validate(form), /source of the citation “abāl”/)
  openInvalid(form)
  assert.equal(g._open, true)
  Object.assign(g.citations[1], { source: 'Letter', url: 'nonsense' })
  assert.match(validate(form), /must start with https/)
  Object.assign(g.citations[1], { text: '', url: '' })
  assert.match(validate(form), /needs the passage/)
})

test('synonyms: pairs and groups are kept apart, and only added words are sent', () => {
  const link = (id, direct) => ({ id, headword: `w${id}`, homonym: null, gloss: '', direct })
  const form = toForm({ ...entry([gloss('x')]), synonyms: [link(1, true), link(2, false)], synonym_groups: [{ id: 5, meaning: 'x', entries: [link(2)] }] })
  const payload = toPayload(form, { gendered_pos: [], verbal_pos: [], stemmed_pos: [] })
  assert.deepEqual(payload.synonym_ids, [1])
  assert.deepEqual(payload.synonym_groups, [{ id: 5, meaning: 'x', add_ids: [] }])
  assert.deepEqual([payload.see_also_entry_ids, payload.see_also_groups], [[], []])
})

test('words under “See also” are sent like synonyms, apart from the links', () => {
  const link = (id, direct) => ({ id, headword: `w${id}`, homonym: null, gloss: '', direct })
  const form = toForm({ ...entry([gloss('x')]), see_also: [{ label: '', url: 'https://a.org', article: null }],
    see_also_entries: [link(1, true), link(2, false)], see_also_groups: [{ id: 5, meaning: 'names', entries: [link(2)] }] })
  const payload = toPayload(form, { gendered_pos: [], verbal_pos: [], stemmed_pos: [] })
  assert.deepEqual([payload.see_also_entry_ids, payload.see_also_groups, payload.see_also.length], [[1], [{ id: 5, meaning: 'names', add_ids: [] }], 1])
  assert.deepEqual([payload.synonym_ids, payload.synonym_groups], [[], []])
})
