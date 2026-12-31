import { splitForms } from './format.js'
import { irregularToForm, irregularToPayload, newIrregular } from './inflection.js'
import { groupToForm } from './wordGroups.js'
// Converting between the API's entry shape and the editor's form state.

let seq = 0
const key = () => `k${++seq}`

const badUrl = (u) => u.trim() && !/^https?:\/\/\S+$/i.test(u.trim())

/** Period a new meaning starts in. */
export const DEFAULT_PERIOD = 'classical'

/** When a meaning was in use, in words: “Classical → today”, “Mediæval only”. */
export function spanText(first, last, periods) {
  const name = (slug) => periods.find((p) => p.slug === slug)?.name ?? '—'
  if (!last) return `${name(first)} → today`
  return first === last ? `${name(first)} only` : `${name(first)} → ${name(last)}`
}

// In the form a meaning, cognate or link is a line that opens (_open) into its fields. New ones
// start open. _show: the optional fields shown; one stays while it is emptied and retyped.
export function newGloss(period = DEFAULT_PERIOD) {
  return {
    _key: key(), _open: true, _show: {}, id: null, emoji: '', text: '', labelsText: '', note: '', origin: '',
    first_period: period, last_period: null, tags: [], varieties: [], date_added: '', examples: [], citations: [], pictures: [], subsenses: [],
  }
}

const CITATION_FIELDS = ['text', 'translation', 'date', 'author', 'source', 'locator', 'url', 'note']
export const newExample = () => ({ _key: key(), id: null, text: '', translation: '', note: '', recording: null })
/** A passage quoted from a source. */
export const newCitation = () => ({ _key: key(), id: null, recording: null, ...Object.fromEntries(CITATION_FIELDS.map((f) => [f, ''])) })
const citationFilled = (c) => CITATION_FIELDS.some((f) => c[f].trim())
/** What is wrong with a citation; one left empty is not saved, so nothing is. */
function citationProblem(c) {
  if (!citationFilled(c)) return ''
  if (!c.text.trim()) return `The citation from “${c.source.trim() || '…'}” needs the passage it quotes.`
  if (!c.source.trim()) return `Give the source of the citation “${c.text.trim()}”.`
  if (badUrl(c.url)) return `The link of the citation from “${c.source.trim()}” must start with https://.`
  return ''
}

export function newPos(pos = 'noun') {
  return { _key: key(), id: null, pos, gender: '', transitivity: '', stem: '', number: '', stative_past: false, irregular: newIrregular(), inflection_notes: '', glosses: [newGloss()] }
}

/** What the word is in a variety (dialect), one or more forms separated by commas. */
export const newVarietyForms = ({ id, name }, forms = '') => ({ variety_id: id, variety: name, forms })

// a link to another page, or to an article ({ id, section, slug, title })
export const newSeeAlso = (article = null, url = '', label = '') => ({ _key: key(), _open: !article, label, url, article })

export function blankEntry(kind = 'word') {
  return {
    id: '', // new entries only: a chosen number (#id); empty = the next free one
    kind, headword: '', recording: null, forms: '', variety_forms: [], varieties: [], etymology: '', etymology_links: [], roots: [], synonyms: [], synonym_groups: [], borrowings: [], cognates: [], see_also: [], see_also_entries: [], see_also_groups: [], notes: '',
    date_added: new Date().toISOString().slice(0, 10),
    needs_review: false, review_note: '', parts_of_speech: [newPos()],
  }
}

/** A recording with the text it was saved with, to notice when another is written. */
const heard = (recording, said) => (recording ? { ...recording, said } : null)

function glossToForm(g) {
  return {
    _key: key(), _open: false, _show: { note: !!g.note, origin: !!g.origin, date: !!g.date_added }, id: g.id, emoji: g.emoji, text: g.text,
    labelsText: g.labels.map((l) => l.name).join(', '), note: g.note, origin: g.origin,
    first_period: g.first_period, last_period: g.last_period, tags: [...g.tags], varieties: [...(g.varieties || [])], date_added: g.date_added || '',
    examples: g.examples.map((e) => ({ ...e, _key: key(), recording: heard(e.recording, e.text) })),
    citations: (g.citations || []).map((c) => ({ ...c, _key: key(), recording: heard(c.recording, c.text) })), subsenses: g.subsenses.map(glossToForm),
    pictures: (g.pictures || []).map((p) => ({ ...p })),
  }
}

/** A cognate row in the editor; `parent` is the `_key` of the row it sits under. */
export function newCognate(parent = null, language = '') {
  return { _key: key(), _open: true, parent, language, form: '', gloss: '', url: '', _custom: false }
}

/** Cognates with their depth, parents before children, siblings in order (the display order). */
export function cognateTree(rows) {
  const keys = new Set(rows.map((c) => c._key))
  const children = (parent) => rows.filter((c) => (keys.has(c.parent) ? c.parent : null) === parent)
  const out = []
  const walk = (parent, depth) => {
    for (const c of children(parent)) {
      out.push({ row: c, depth })
      walk(c._key, depth + 1)
    }
  }
  walk(null, 0)
  return out
}

export function toForm(entry) {
  const form = {
    kind: entry.kind, headword: entry.headword, recording: heard(entry.recording, entry.headword), forms: entry.forms.join(', '),
    variety_forms: (entry.variety_forms || []).map((v) => newVarietyForms({ id: v.variety_id, name: v.variety }, v.forms.join(', '))),
    varieties: [...(entry.varieties || [])],
    etymology: entry.etymology, etymology_links: entry.etymology_links.map((l) => ({ ...l, derived: l.derived !== false })),
    roots: [...(entry.roots || [])], synonyms: (entry.synonyms || []).filter((l) => l.direct !== false),
    synonym_groups: (entry.synonym_groups || []).map(groupToForm),
    borrowings: entry.borrowings.map((b) => ({ _key: key(), language: b.language, kind: b.kind })),
    cognates: cognatesToForm(entry.cognates || []),
    see_also: (entry.see_also || []).map((l) => ({ _key: key(), _open: false, label: l.label, url: l.url, article: l.article || null })),
    see_also_entries: (entry.see_also_entries || []).filter((l) => l.direct !== false),
    see_also_groups: (entry.see_also_groups || []).map(groupToForm),
    updated_at: entry.updated_at, // sent back, so a save over someone else's newer one is refused
    notes: entry.notes, date_added: entry.date_added || '', needs_review: entry.needs_review,
    review_note: entry.review_note,
    parts_of_speech: entry.parts_of_speech.map((p) => ({
      _key: key(), id: p.id, pos: p.pos, gender: p.gender, transitivity: p.transitivity, stem: p.stem,
      number: p.number || '', stative_past: !!p.stative_past, irregular: irregularToForm(p.irregular),
      inflection_notes: p.inflection_notes, glosses: p.glosses.map(glossToForm),
    })),
  }
  // the only meaning of a word is what one most likely came to edit
  const all = allGlosses(form)
  if (all.length === 1) all[0]._open = true
  return form
}

/** Every meaning in the form, sub-senses included. */
export function allGlosses(form) {
  const walk = (gs) => gs.flatMap((g) => [g, ...walk(g.subsenses)])
  return form.parts_of_speech.flatMap((p) => walk(p.glosses))
}

/** Open the closed lines `validate` may complain about, so what is missing can be seen. */
export function openInvalid(form) {
  for (const g of allGlosses(form)) if (!g.text.trim() || g.citations.some(citationProblem)) g._open = true
  for (const c of form.cognates) if ((c.form.trim() && !c.language.trim()) || (c._custom && badUrl(c.url))) c._open = true
  for (const l of form.see_also) if (badUrl(l.url)) l._open = true
}

function cognatesToForm(list) {
  const keys = new Map(list.map((c) => [c.id, key()]))
  return list.map((c) => ({
    _key: keys.get(c.id), _open: false, parent: c.parent_id ? keys.get(c.parent_id) ?? null : null,
    language: c.language, form: c.form, gloss: c.gloss, url: c.url, _custom: !!c.url,
  }))
}

function glossToPayload(g) {
  return {
    id: g.id, emoji: g.emoji.trim(), text: g.text.trim(), note: g.note, origin: g.origin,
    labels: g.labelsText.split(',').map((s) => s.trim()).filter(Boolean),
    first_period: g.first_period, last_period: g.last_period || null, tags: g.tags, variety_ids: g.varieties.map((v) => v.id),
    date_added: g.date_added || null,
    examples: g.examples.filter((e) => e.text.trim()).map(({ id, text, translation, note, recording }) => ({ id: id ?? null, text, translation, note, recording_id: recording?.id ?? null })),
    citations: g.citations.filter(citationFilled)
      .map((c) => ({ id: c.id ?? null, recording_id: c.recording?.id ?? null, ...Object.fromEntries(CITATION_FIELDS.map((f) => [f, c[f].trim()])) })),
    pictures: (g.pictures || []).map(({ id, caption, caption_translation }) => ({ id, caption: (caption || '').trim(), translation: (caption_translation || '').trim() })),
    subsenses: g.subsenses.map(glossToPayload),
  }
}

const groupToPayload = (g) => ({ id: g.id, meaning: g.meaning.trim(), add_ids: g.added })

export function toPayload(form, meta) {
  return {
    kind: form.kind, headword: form.headword.trim(), recording_id: form.recording?.id ?? null, forms: splitForms(form.forms),
    variety_forms: form.variety_forms.map((v) => ({ variety_id: v.variety_id, forms: splitForms(v.forms) })).filter((v) => v.forms.length),
    variety_ids: form.varieties.map((v) => v.id),
    etymology: form.etymology, notes: form.notes,
    etymology_link_ids: form.etymology_links.map((l) => l.id),
    etymology_compare_ids: form.etymology_links.filter((l) => !l.derived).map((l) => l.id),
    root_ids: form.roots.map((r) => r.id),
    synonym_ids: form.synonyms.map((l) => l.id),
    synonym_groups: form.synonym_groups.map(groupToPayload),
    borrowings: form.borrowings.filter((b) => b.language.trim()).map((b) => ({ language: b.language.trim(), kind: b.kind })),
    // parents before children; a row without a form is left out (with anything under it)
    cognates: (() => {
      const kept = new Set()
      const out = []
      for (const { row: c } of cognateTree(form.cognates || [])) {
        if (!c.form.trim() || (c.parent && !kept.has(c.parent))) continue
        kept.add(c._key)
        out.push({
          key: c._key, parent: c.parent, language: c.language.trim(), form: c.form.trim(),
          gloss: c.gloss.trim(), url: c._custom ? c.url.trim() : '',
        })
      }
      return out
    })(),
    see_also: (form.see_also || []).filter((l) => l.article || l.url.trim())
      .map((l) => ({ label: l.label.trim(), url: l.url.trim(), article_id: l.article?.id ?? null })),
    see_also_entry_ids: form.see_also_entries.map((l) => l.id),
    see_also_groups: form.see_also_groups.map(groupToPayload),
    base_updated_at: form.updated_at || null,
    date_added: form.date_added || null, needs_review: form.needs_review, review_note: form.review_note,
    parts_of_speech: form.parts_of_speech.map((p) => ({
      id: p.id, pos: p.pos,
      gender: meta.gendered_pos.includes(p.pos) ? p.gender : '',
      transitivity: meta.verbal_pos.includes(p.pos) ? p.transitivity : '',
      stem: meta.stemmed_pos.includes(p.pos) ? p.stem : '',
      number: meta.stemmed_pos.includes(p.pos) ? p.number : '', stative_past: meta.verbal_pos.includes(p.pos) && p.stative_past, irregular: irregularToPayload(p.irregular),
      glosses: p.glosses.map(glossToPayload),
    })),
  }
}

/** Find problems before sending, so errors point at the right place. */
export function validate(form) {
  if (!form.headword.trim()) return 'The word itself can’t be empty.'
  const cognate = (form.cognates || []).find((c) => c.form.trim() && !c.language.trim())
  if (cognate) return `Give the language of the cognate “${cognate.form.trim()}”.`
  const badLink = (form.cognates || []).find((c) => c._custom && c.url.trim() && !/^https?:\/\/\S+$/i.test(c.url.trim()))
  if (badLink) return `The link of “${badLink.form.trim() || 'a cognate'}” must start with https://.`
  const badSee = (form.see_also || []).find((l) => l.url.trim() && !/^https?:\/\/\S+$/i.test(l.url.trim()))
  if (badSee) return `The see-also link “${badSee.label.trim() || badSee.url.trim()}” must start with https://.`
  if (!form.parts_of_speech.length) return 'Add at least one part of speech.'
  const walk = (gs) => gs.every((g) => g.text.trim() && walk(g.subsenses))
  if (!form.parts_of_speech.some((p) => p.glosses.length)) return 'Add at least one meaning.'
  if (!form.parts_of_speech.every((p) => walk(p.glosses))) return 'Every meaning needs some text (or remove the empty one).'
  return allGlosses(form).flatMap((g) => g.citations).map(citationProblem).find(Boolean) || ''
}
