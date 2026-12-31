// Filters typed into the search of the word list: “topic:ani” suggests the topics that match, and the
// one picked becomes a filter, while what was typed of it leaves the search. “:” alone suggests what
// can be typed. What there is to filter by, and the values, are those of the panel (columns.js).
import { fold } from './floating.js'
import { describeFilter, splitList } from './columns.js'

/** What is typed for a filter → its `param`; the first of several names is the one suggested. */
const NAMES = {
  variety: ['variety', 'dialect'],
  starts: ['starts'],
  ends: ['ends'],
  contains: ['contains'],
  pos: ['pos'],
  gender: ['gender'],
  transitivity: ['valency', 'transitivity'],
  stem: ['stem'],
  meaning: ['meaning'],
  tag: ['topic', 'tag'],
  label: ['label'],
  origin: ['attested'],
  period: ['period'],
  etym_type: ['origin'],
  language: ['from', 'language'],
  root: ['root'],
  cognate: ['cognate'],
  formed_with: ['formed', 'with'],
  etymology: ['etymology'],
}
/** Filters that are only on or off are values of these two. */
const CHECKS = {
  has: { examples: 'examples', citations: 'citations', synonyms: 'synonyms', multi_pos: 'multiple parts of speech', later: 'later meanings' },
  is: { homonyms: 'homonym', obsolete: 'obsolete', variety_only: 'variety only', review: 'for review', no_root: 'without a root' },
}

/** What can be typed before a colon: [{ name, also, label, section? , checks? }], for the filter
 * groups there are and the filters that are set. */
export function shorthands(groups, query = {}) {
  const sections = groups.flatMap((g) => g.sections)
  const out = sections.filter((s) => NAMES[s.param]).map((s) => {
    const [name, ...also] = NAMES[s.param]
    return { name, also, label: s.label, section: s }
  })
  for (const [name, labels] of Object.entries(CHECKS)) {
    const checks = sections.filter((s) => labels[s.param] && (!s.needs || query[s.needs]))
      .map((s) => ({ param: s.param, label: labels[s.param], hint: s.label }))
    if (checks.length) out.push({ name, also: [], label: checks.map((c) => c.label).join(', '), checks })
  }
  return out
}

/** The filter being typed before the caret: { start, end, value, of }, or null. `of` is one of the
 * shorthands, or null after a colon alone. The value may have spaces: “topic:body parts”. */
export function typedFilter(text, caret, known) {
  let found = null
  for (const m of text.slice(0, caret).matchAll(/(?<!\S)(\p{L}*):/gu)) {
    const name = m[1].toLowerCase()
    const of = known.find((k) => k.name === name || k.also.includes(name)) || null
    const value = text.slice(m.index + m[0].length, caret)
    if (of || (!name && /^\p{L}*$/u.test(value))) found = { start: m.index, end: caret, value: value.trim(), of }
  }
  return found
}

/** The text without the filter being typed. */
export const withoutTyped = (text, typed) => [text.slice(0, typed.start).trimEnd(), text.slice(typed.end).trimStart()].filter(Boolean).join(' ')

/** What to search for: the text without the filter being typed, or any typed before it and not picked. */
export function searchedText(text, typed, known) {
  while (typed) {
    const before = text.slice(0, typed.start).trimEnd().length
    text = withoutTyped(text, typed)
    typed = typedFilter(text, before, known)
  }
  return text
}

// “🐟 Fish” is found by “fish”, “*h₂wes-” by “h2w”
const key = (s) => fold(String(s).normalize('NFKC')).replace(/^[^\p{L}\p{N}]+/u, '').trim()

/** The options that match: those that start with the text first. */
function matching(options, text, names = (o) => [o.label]) {
  const q = key(text)
  if (!q) return text ? [] : options
  const rank = (o) => {
    const all = names(o).map(key)
    return all.includes(q) ? 0 : all.some((n) => n.startsWith(q)) ? 1 : all.some((n) => n.includes(q)) ? 2 : 3
  }
  return options.map((o) => [rank(o), o]).filter(([r]) => r < 3).sort(([a], [b]) => a - b).map(([, o]) => o)
}

/** What to suggest for the filter being typed, as options of an OptionList. Those that filter have a
 * `patch` of the query; those that only complete the name have `insert`. `entries` are those found
 * by the value (for “formed with”). */
export function suggestions(typed, { known, groups, query, entries = [] }) {
  const { of, value } = typed
  if (!of) {
    const begun = value.toLowerCase()
    return known.filter((k) => [k.name, ...k.also].some((n) => n.startsWith(begun)))
      .map((k) => ({ value: k.name, label: `${k.name}:`, hint: k.label, insert: `${k.name}:` }))
  }
  if (of.checks) {
    return matching(of.checks, value, (c) => [c.label, c.hint])
      .map((c) => ({ value: c.param, label: c.label, hint: c.hint, patch: { [c.param]: '1' }, on: !!query[c.param] }))
  }
  const { type, param, options } = of.section
  if (type === 'text') {
    return value ? [{ value, label: describeFilter(param, value, groups).text, patch: { [param]: value } }] : []
  }
  if (type === 'entry') return entries.map((e) => ({ ...e, patch: { [param]: String(e.value) } }))
  const chosen = splitList(query[param])
  return matching(options, value).map((o) => ({
    value: o.value,
    label: o.label,
    hint: o.help || (o.count != null ? String(o.count) : ''),
    on: chosen.includes(o.value),
    // several of the same kind: any of them, as in the panel
    patch: { [param]: type === 'multi' ? [...new Set([...chosen, o.value])].join(',') : o.value },
  }))
}
