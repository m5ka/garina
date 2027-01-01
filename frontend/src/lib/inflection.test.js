import test from 'node:test'
import assert from 'node:assert/strict'
import { cellText, editableSections, editableTables, firstForm, irregularToForm, irregularToPayload, isPersonal, personalCell, setPersonalCell, newIrregular, otherGenders, presentGiven, principalParts, stemParts, superlatives, verbGroups } from './inflection.js'

const cases = (nominative, genitive = 'x') => ({ nominative: [nominative], accusative: ['x'], genitive: [genitive], dative: ['x'] })
const water = { tables: [{ gender: 'neuter', numbers: { plural: cases('wadan'), singular: cases('wadar', 'wadares') } }] }

test('cells', () => {
  assert.equal(cellText(['mēn', 'men']), 'mēn / men')
  assert.equal(cellText([]), '—')
})

test('the declension at a glance', () => {
  const text = (i) => principalParts(i).map((p) => `${p.label} ${p.form}`).join(', ')
  assert.equal(text(water), 'gen. wadares, pl. wadan')
  assert.equal(text({ tables: [{ gender: 'neuter', numbers: { both: cases('nebas', 'nebases') } }] }), 'gen. nebases')
  assert.equal(text({ tables: [{ gender: 'masculine', numbers: { plural: cases('esanes', 'esanām') } }] }), 'gen. esanām')
  const adjective = ['masculine', 'feminine', 'neuter'].map((gender, i) => ({ gender, numbers: { singular: cases(['welas', 'welā', 'welam'][i]) } }))
  assert.equal(text({ tables: adjective }), 'f. welā, n. welam')
  assert.equal(text({ tables: [] }), '')
})

test('special stems', () => {
  const text = (...args) => stemParts(...args).map((p) => `${p.label} ${p.form}`).join(', ')
  assert.equal(text({ stem: 'wadar', plural_stem: 'wadan' }, 'wadar'), 'stem wadar-, plural stem wadan-')
  assert.equal(text({ stem: 'an' }, '-ān'), 'stem -an-')
  assert.equal(text({ present_participle_stem: 'ja' }), 'present participle stem ja-')
  const sections = [{ name: 'present_participle', forms: { masculine: ['jants'] } }, { name: 'past_participle', forms: { masculine: ['ilas'] } }]
  assert.equal(text({ past_stem: 'ēj', present_participle_stem: 'ja', past_participle_stem: 'i' }, 'eitei', { sections }), 'past stem ēj-, present participle jants, past participle ilas')
  assert.equal(text({}, 'eitei', { sections }), '')
  assert.equal(text({ optative_stem: 'gamjē' }, 'cemetei', { sections: [{ name: 'optative', forms: { '1sg': ['gamjēmi'] } }] }), 'optative gamjēmi')
  assert.equal(text({}, 'eitei', { sections }, { verb_forms: { past_participle: { masculine: ['ilas'] } } }), 'past participle ilas')
  assert.equal(text(), '')
})

test('superlatives', () => {
  const tables = [{ gender: 'masc/fem', numbers: { singular: cases('weljās') } }, { gender: 'neuter', numbers: { both: cases('weljas') } }]
  assert.deepEqual(superlatives({ form: 'weljās', tables }), ['ēn weljās', 'nā weljās', 'ed weljas'])
  assert.deepEqual(superlatives({ form: 'x', tables: [] }), ['ēn x', 'nā x'])
})

const same = { stem_type: '', stem: '', plural_stem: '' }
const by_gender = { feminine: same, neuter: same }

test('genders with a declension of their own', () => {
  const form = irregularToForm({ stem: 'faw', by_gender: { feminine: { stem_type: 'a-stem' } } })
  assert.deepEqual(form.by_gender, { feminine: { ...same, stem_type: 'a-stem' }, neuter: same })
  form.by_gender.neuter.stem = ' fau '
  assert.deepEqual(irregularToPayload(form).by_gender, { feminine: { ...same, stem_type: 'a-stem' }, neuter: { ...same, stem: 'fau' } })
  assert.deepEqual(otherGenders({ pos: 'determiner', gender: '' }), ['feminine', 'neuter'])
  assert.deepEqual(otherGenders({ pos: 'pronoun', gender: 'variable' }), ['feminine', 'neuter'])
  assert.deepEqual(otherGenders({ pos: 'noun', gender: 'variable' }), ['feminine'])
  assert.deepEqual(otherGenders({ pos: 'pronoun', gender: '' }), [])
  assert.deepEqual(otherGenders({ pos: 'noun', gender: 'neuter' }), [])
})

test('irregular forms to fields and back', () => {
  const stored = { by_gender, stem: 'wel', plural_stem: '', past_stem: '', intentional_stem: '', optative_stem: '', present_participle_stem: '', past_participle_stem: '', possessive: '', possessive_stem: '', verb_forms: {}, genders: {}, comparatives: ['weljās', 'badjās'], forms: { masculine: { singular: { genitive: ['a', 'b'], dative: [] } } } }
  const form = irregularToForm(stored)
  assert.equal(form.forms['masculine|singular|genitive'], 'a, b')
  assert.deepEqual(irregularToPayload(form), stored)
  form.forms['masculine|singular|genitive'] = ' ' // emptied: regular again
  form.comparatives = '-'
  assert.deepEqual(irregularToPayload(form), { ...stored, comparatives: [], forms: { masculine: { singular: { dative: [] } } } })
  assert.deepEqual(irregularToForm(null), newIrregular())
  assert.deepEqual(irregularToPayload(newIrregular()), { by_gender, stem: '', plural_stem: '', past_stem: '', intentional_stem: '', optative_stem: '', present_participle_stem: '', past_participle_stem: '', possessive: '', possessive_stem: '', comparatives: null, forms: {}, verb_forms: {}, genders: {} })
})

test('forms of a word without gender', () => {
  const form = { ...newIrregular(), forms: { '|singular|nominative': 'mī' } }
  assert.deepEqual(irregularToPayload(form).forms, { '': { singular: { nominative: ['mī'] } } })
})

test('personal pronouns', () => {
  const mi = { pos: 'pronoun', gender: '', stem: '', number: 'singular' }
  assert.ok(isPersonal(mi))
  assert.ok(!isPersonal({ pos: 'pronoun', gender: 'variable', stem: 'a-stem' }))
  const form = irregularToForm({ possessive: 'mēn', forms: { '': { singular: { accusative: ['me'] } } } })
  assert.equal(irregularToPayload(form).possessive, 'mēn')
  assert.equal(personalCell(form.forms, 'accusative'), 'me')
  setPersonalCell(form.forms, 'accusative', 'mē')
  assert.deepEqual(irregularToPayload(form).forms, { '': { both: { accusative: ['mē'] } } })
  setPersonalCell(form.forms, 'accusative', '')
  assert.deepEqual(form.forms, {})
  const genitive = (gender, text) => ({ gender, numbers: { both: { genitive: [text] } } })
  const tables = [{ gender: '', numbers: { both: { nominative: ['mī'] } } }, genitive('masc/fem', 'mēn'), genitive('neuter', 'men')]
  assert.deepEqual(principalParts({ personal: true, tables }), [{ label: 'gen.', form: 'mēn / men' }])
})

test('tables to fill in', () => {
  const shape = (tables) => tables.map((t) => `${t.gender}: ${Object.keys(t.numbers)}`)
  const noun = { pos: 'noun', gender: 'neuter', number: '' }
  const shared = { tables: [{ gender: 'neuter', numbers: { both: cases('krfas') } }] }
  assert.deepEqual(shape(editableTables(shared, null, noun)), ['neuter: both'])
  assert.deepEqual(shape(editableTables(shared, null, noun, ['neuter'])), ['neuter: singular,plural'])
  assert.deepEqual(shape(editableTables(shared, { forms: { 'neuter|plural|nominative': 'krefsā' } }, noun)), ['neuter: singular,plural'])
  assert.deepEqual(shape(editableTables(water, { forms: { 'feminine|singular|nominative': 'x' } }, noun)), ['neuter: plural,singular', 'feminine: singular'])
  assert.deepEqual(shape(editableTables(null, null, { pos: 'pronoun', gender: '', number: 'singular' })), [': singular'])
  assert.deepEqual(shape(editableTables(null, null, { pos: 'adjective', gender: '', number: '' })).length, 3)
  assert.deepEqual(shape(editableTables(null, null, { pos: 'determiner', gender: '', number: '' })).length, 3)
})

const persons = ['1sg', '2sg', '3sg', '1pl_incl', '1pl_excl', '2pl', '3pl']
const section = (name, cells = persons) => ({ name, forms: Object.fromEntries(cells.map((c) => [c, [`${name} ${c}`]])) })
const genders = ['masculine', 'feminine', 'neuter']
const verb = [section('present'), section('past'), section('imperative', ['2sg', '2pl']), section('present_participle', genders), section('past_participle', genders)]

test('a verb as tables', () => {
  const groups = verbGroups(verb)
  assert.deepEqual(groups.map((g) => g.title), ['Present', 'Stative past', 'Imperative', 'Participles'])
  const [present, , imperative, participles] = groups
  assert.deepEqual(present.rows.map((r) => r.cells.map((c) => c?.person)), [['1sg', '1pl_incl'], [undefined, '1pl_excl'], ['2sg', '2pl'], ['3sg', '3pl']])
  assert.equal(present.rows[0].cells[0].span, 2)
  assert.equal(firstForm(present), 'present 1sg')
  assert.equal(imperative.rows.length, 1)
  assert.deepEqual(participles.columns, ['Masc.', 'Fem.', 'Neut.'])
  assert.deepEqual(participles.rows[1].cells.map((c) => c.forms[0]), genders.map((g) => `past_participle ${g}`))
  assert.deepEqual(verbGroups(), [])
})

test('the conjugation at a glance', () => {
  const labels = (sections) => principalParts({ tables: [], sections }).map((p) => p.label)
  assert.deepEqual(labels(verb), ['1 sg.', '3 pl.', 'past', 'part.'])
  assert.deepEqual(labels([section('present')]), ['1 sg.', '3 pl.'])
})

test('irregular forms of a verb', () => {
  const names = (regular, p) => editableSections(regular, p).map((s) => s.name)
  assert.deepEqual(names({ sections: verb.slice(0, 1) }, { transitivity: 'stative', stative_past: false }),
    ['present', 'intentional', 'optative', 'present_participle', 'past_participle'])
  assert.ok(names(null, { transitivity: '', stative_past: true }).includes('past'))
  const form = irregularToForm({ past_stem: 'sta', verb_forms: { present: { '1sg': ['esmi'] } } })
  assert.equal(form.forms['verb|present|1sg'], 'esmi')
  assert.equal(presentGiven(form), false)
  for (const p of persons) form.forms[`verb|present|${p}`] = 'x'
  assert.equal(presentGiven(form), true)
  const payload = irregularToPayload(irregularToForm({ past_stem: 'sta', verb_forms: { present: { '1sg': ['esmi'] } } }))
  assert.deepEqual([payload.past_stem, payload.verb_forms, payload.forms], ['sta', { present: { '1sg': ['esmi'] } }, {}])
})

test('numerals: a form for each gender', () => {
  const genders = { feminine: ['dwās'], neuter: ['dwā'] }
  assert.deepEqual(irregularToPayload(irregularToForm({ genders })).genders, genders)
  assert.deepEqual(principalParts({ tables: [], genders: { masculine: ['dwai'], ...genders } }).map((p) => `${p.label} ${p.form}`), ['f. dwās', 'n. dwā'])
})
