// The declension and conjugation tables the API gives (backend/dictionary/inflection.py and
// conjugation.py), and the editor's fields for irregular forms.

export const CASES = ['nominative', 'accusative', 'genitive', 'dative']
export const NUMBERS = ['singular', 'plural', 'both']
export const NUMBER_NAMES = { singular: 'Singular', plural: 'Plural', both: 'Singular and plural' }
export const genderName = (g) => (g === 'masc/fem' ? 'masculine and feminine' : g)

/** The numbers a table has, in order. */
export const numbersOf = (table) => NUMBERS.filter((n) => table.numbers[n])

/** The forms in a cell, as text; a form that doesn't exist is a dash. */
export const cellText = (forms) => (forms?.length ? forms.join(' / ') : '—')

// --- verbs

const PERSON_ROWS = [
  ['1st incl.', 'first person; “we” with you', '1sg', '1pl_incl'], ['1st excl.', 'first person; “we” without you', null, '1pl_excl'],
  ['2nd', 'second person', '2sg', '2pl'], ['3rd', 'third person', '3sg', '3pl'],
]
const PARTICIPLE_GENDERS = { 'Masc.': 'masculine', 'Fem.': 'feminine', 'Neut.': 'neuter' }
const VERB_GROUPS = [
  ['Present', ['present']], ['Stative past', ['past']], ['Intentional', ['intentional']], ['Optative', ['optative']],
  ['Imperative', ['imperative']], ['Participles', ['present_participle', 'past_participle']],
]
const PARTICIPLES = { present_participle: 'present', past_participle: 'past' }
const PERSONS = PERSON_ROWS.flatMap(([, , sg, pl]) => [sg, pl]).filter(Boolean)

/** A verb's sections as tables to show, one for each tense and mood and one for the participles:
 * rows of cells, null where the cell above goes on. */
export function verbGroups(sections = []) {
  const found = Object.fromEntries(sections.map((s) => [s.name, s.forms]))
  const cell = (section, person) => ({ section, person, forms: found[section]?.[person] })
  return VERB_GROUPS.map(([title, names]) => [title, names.filter((n) => found[n])]).filter(([, names]) => names.length).map(([title, names]) => {
    const [name] = names
    if (title === 'Participles') {
      return { title, columns: Object.keys(PARTICIPLE_GENDERS), rows: names.map((n) => ({
        label: PARTICIPLES[n], title: `${PARTICIPLES[n]} participle`, cells: Object.values(PARTICIPLE_GENDERS).map((g) => cell(n, g)),
      })) }
    }
    const rows = name === 'imperative' ? PERSON_ROWS.filter(([, , sg]) => sg === '2sg') : PERSON_ROWS
    return { title, columns: ['Singular', 'Plural'], rows: rows.map(([label, meaning, sg, pl]) => ({
      label, title: meaning, cells: [sg && { ...cell(name, sg), ...(sg === '1sg' && { span: 2 }) }, cell(name, pl)],
    })) }
  })
}

/** The first form of a table, which stands for it while it is closed. */
export const firstForm = (group) => cellText(group.rows[0].cells[0].forms)

/** The sections to fill in: those the verb has, and all it could have if it isn't conjugated by rule. */
export function editableSections(regular, { transitivity, stative_past: past }) {
  const known = Object.fromEntries((regular?.sections || []).map((s) => [s.name, s.forms]))
  return VERB_GROUPS.flatMap(([, names]) => names)
    .filter((n) => known[n] || (n === 'past' ? past : n !== 'imperative' || transitivity !== 'stative'))
    .map((name) => ({ name, forms: known[name] || {} }))
}

/** Whether all of the present is given, which a verb that can't be conjugated by rule needs. */
export const presentGiven = (form) => PERSONS.every((p) => form?.forms[cellKey(VERB, 'present', p)]?.trim())

/** A word's special stems, to show: “stem wadar-, plural stem wadan-”; those of a suffix with a hyphen
 * before them too. Irregular moods and participles are shown by their first form: “present participle jants”,
 * “optative cemjēmi”; by their stem only where there is no table to take that from. */
export function stemParts(stems = {}, headword = '', { sections = [] } = {}, irregular = null) {
  const before = headword.startsWith('-') ? '-' : ''
  const shown = (stem) => stem && `${before}${stem}-`
  const formed = (name, cell) => {
    const label = name.replace('_', ' ')
    const stem = stems[`${name}_stem`]
    const forms = sections.find((s) => s.name === name)?.forms[cell]
    const special = stem || irregular?.verb_forms?.[name]?.[cell]
    return special && forms?.length ? [label, cellText(forms)] : [`${label} stem`, shown(stem)]
  }
  return [['stem', shown(stems.stem)], ['plural stem', shown(stems.plural_stem)], ['past stem', shown(stems.past_stem)],
    formed('intentional', '1sg'), formed('optative', '1sg'), formed('present_participle', 'masculine'), formed('past_participle', 'masculine')]
    .filter(([, form]) => form).map(([label, form]) => ({ label, form }))
}

/** What tells the inflection of a word at a glance: “gen. wadares, pl. wadan”. */
export function principalParts({ tables, sections, genders, personal }) {
  if (personal) return [{ label: 'gen.', form: tables.flatMap((t) => t.numbers.both.genitive || []).join(' / ') }].filter((p) => p.form)
  if (genders?.feminine) return [['f.', genders.feminine], ['n.', genders.neuter]].map(([label, forms]) => ({ label, form: cellText(forms) }))
  if (sections?.length) {
    const forms = (name, cell) => cellText(sections.find((s) => s.name === name)?.forms[cell])
    return [['1 sg.', forms('present', '1sg')], ['3 pl.', forms('present', '3pl')], ['past', forms('past', '1sg')], ['part.', forms('past_participle', 'masculine')]]
      .filter(([, form]) => form !== '—').map(([label, form]) => ({ label, form }))
  }
  const [first, ...others] = tables
  if (!first) return []
  const cell = (table, number, c) => table.numbers[number]?.[c]?.[0]
  const parts = others.length
    ? others.map((t) => [{ feminine: 'f.', neuter: 'n.' }[t.gender], cell(t, numbersOf(t)[0], 'nominative')])
    : [['gen.', cell(first, numbersOf(first)[0], 'genitive')], ['pl.', first.numbers.singular && cell(first, 'plural', 'nominative')]]
  return parts.filter(([label, form]) => label && form).map(([label, form]) => ({ label, form }))
}

/** The superlative is the comparative after a pronoun: ēn weljās, nā weljās, ed weljas. */
export function superlatives({ form, tables }) {
  const neuter = tables.find((t) => t.gender === 'neuter')
  return [`ēn ${form}`, `nā ${form}`, ...(neuter ? [`ed ${neuter.numbers[numbersOf(neuter)[0]].nominative[0]}`] : [])]
}

// --- the editor: every form is a text, by `cellKey`, where nothing means the regular form and a dash that there is none
export const NONE = '–'
export const cellKey = (gender, number, c) => `${gender}|${number}|${c}`
export const VERB = 'verb' // in place of the gender, for the forms of verbs: verb|present|1sg
export const GENDERS = 'genders' // and for the forms of numerals: genders|feminine|
export const STEMS = ['stem', 'plural_stem', 'past_stem', 'intentional_stem', 'optative_stem', 'present_participle_stem', 'past_participle_stem']
const stemsOf = (from) => Object.fromEntries(STEMS.map((k) => [k, from[k]?.trim() || '']))
// what a gender can have of its own, where it isn't declined like the rest of the word
const OWN = ['stem_type', 'stem', 'plural_stem']
const ownOf = (from) => Object.fromEntries(OWN.map((k) => [k, from?.[k]?.trim() || '']))
// of a personal pronoun
const POSSESSIVE = ['possessive', 'possessive_stem']
const possessiveOf = (from) => Object.fromEntries(POSSESSIVE.map((k) => [k, from[k]?.trim() || '']))
const byGender = (from) => ({ feminine: ownOf(from?.feminine), neuter: ownOf(from?.neuter) })
export const newIrregular = () => ({ ...stemsOf({}), ...possessiveOf({}), by_gender: byGender(), comparatives: '', forms: {} })

/** Whether a word has no gender of its own, but forms for all three (as in the backend). */
const likeAdjective = ({ pos, gender }) => pos === 'adjective' || (gender === 'variable' && pos !== 'noun') || (pos === 'determiner' && !gender)

/** Whether a word is a personal pronoun, like mī: those have neither gender nor stem type (as in the backend). */
export const isPersonal = ({ pos, gender, stem }) => pos === 'pronoun' && !gender && !stem

/** The text of a personal pronoun's case, whichever number it was stored under, and putting one there.
 * (The genitive of the neuter, if it is another, is a field of its own.) */
export const personalCell = (forms, c) => ['both', 'singular', 'plural'].map((n) => forms[cellKey('', n, c)]).find((t) => t?.trim()) || ''
export function setPersonalCell(forms, c, text) {
  for (const n of NUMBERS) delete forms[cellKey('', n, c)]
  if (text.trim()) forms[cellKey('', 'both', c)] = text
}

/** The genders that can be declined in their own way: those a word has besides the headword's. */
export const otherGenders = (p) => (likeAdjective(p) ? ['feminine', 'neuter'] : ['variable', 'masc/fem'].includes(p.gender) ? ['feminine'] : [])

const toText = (forms) => (forms.length ? forms.join(', ') : NONE)
/** Forms separated by commas or slashes; undefined for a field left empty. */
function toForms(text) {
  const t = (text || '').trim()
  if (!t) return undefined
  return /^[-–—]$/.test(t) ? [] : t.split(/[,/]/).map((f) => f.trim()).filter(Boolean)
}

export function irregularToForm(irregular) {
  irregular ||= {}
  const form = { ...newIrregular(), ...stemsOf(irregular), ...possessiveOf(irregular), by_gender: byGender(irregular.by_gender) }
  if (irregular.comparatives) form.comparatives = toText(irregular.comparatives)
  for (const [gender, numbers] of Object.entries({ ...irregular.forms, ...(irregular.verb_forms && { [VERB]: irregular.verb_forms }) })) {
    for (const [number, cases] of Object.entries(numbers)) {
      for (const [c, forms] of Object.entries(cases)) form.forms[cellKey(gender, number, c)] = toText(forms)
    }
  }
  for (const [gender, forms] of Object.entries(irregular.genders || {})) form.forms[cellKey(GENDERS, gender, '')] = toText(forms)
  return form
}

export function irregularToPayload(form) {
  const out = { ...stemsOf(form), ...possessiveOf(form), by_gender: byGender(form.by_gender), forms: {}, verb_forms: {}, genders: {}, comparatives: toForms(form.comparatives) ?? null }
  for (const [key, text] of Object.entries(form.forms)) {
    const forms = toForms(text)
    if (!forms) continue
    const [gender, number, c] = key.split('|')
    if (gender === GENDERS) {
      out.genders[number] = forms
      continue
    }
    const own = gender === VERB ? out.verb_forms : (out.forms[gender] ??= {})
    ;(own[number] ??= {})[c] = forms
  }
  return out
}

/** The tables to fill in: the regular ones, any others that forms were given for, or, for a word
 * that can't be declined by rule, empty ones. split: the genders whose plural differs after all. */
export function editableTables(regular, form, { pos, gender, number }, split = []) {
  const given = Object.entries(form?.forms || {}).filter(([, text]) => text.trim()).map(([key]) => key.split('|'))
  let tables = (regular?.tables || []).map((t) => ({ gender: t.gender, numbers: { ...t.numbers } }))
  if (!tables.length) {
    const genders = likeAdjective({ pos, gender }) ? ['masculine', 'feminine', 'neuter']
      : gender === 'variable' ? ['masculine', 'feminine'] : [gender]
    tables = genders.map((g) => ({ gender: g, numbers: Object.fromEntries((number ? [number] : ['singular', 'plural']).map((n) => [n, {}])) }))
  }
  for (const [g, n] of given) {
    let table = tables.find((t) => t.gender === g)
    if (!table) tables.push(table = { gender: g, numbers: {} })
    if (n !== 'both' && table.numbers.both) split = [...split, g]
    else table.numbers[n] ??= {}
  }
  for (const t of tables) {
    if (t.numbers.both && split.includes(t.gender)) t.numbers = { singular: t.numbers.both, plural: t.numbers.both }
  }
  return tables
}
