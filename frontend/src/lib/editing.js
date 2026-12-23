import { splitForms } from './format.js'
// Converting between the API's entry shape and the editor's form state.

let seq = 0
const key = () => `k${++seq}`

/** Period a new meaning starts in. */
export const DEFAULT_PERIOD = 'classical'

export function newGloss(period = DEFAULT_PERIOD) {
  return {
    _key: key(), _open: false, id: null, emoji: '', text: '', labelsText: '', note: '', origin: '',
    first_period: period, last_period: null, tags: [], date_added: '', examples: [], pictures: [], subsenses: [],
  }
}

export function newPos(pos = 'noun') {
  return { _key: key(), id: null, pos, gender: '', transitivity: '', stem: '', inflection_notes: '', glosses: [newGloss()] }
}

// a link to another page, or to an article of the wiki ({ id, slug, title })
export const newSeeAlso = (article = null) => ({ _key: key(), label: '', url: '', article })

export function blankEntry(kind = 'word') {
  return {
    id: '', // new entries only: a chosen number (#id); empty = the next free one
    kind, headword: '', forms: '', etymology: '', etymology_links: [], roots: [], synonyms: [], borrowings: [], cognates: [], see_also: [], notes: '',
    date_added: new Date().toISOString().slice(0, 10),
    needs_review: false, review_note: '', parts_of_speech: [newPos()],
  }
}

function glossToForm(g) {
  return {
    _key: key(), _open: false, id: g.id, emoji: g.emoji, text: g.text,
    labelsText: g.labels.map((l) => l.name).join(', '), note: g.note, origin: g.origin,
    first_period: g.first_period, last_period: g.last_period, tags: [...g.tags], date_added: g.date_added || '',
    examples: g.examples.map((e) => ({ ...e, _key: key() })), subsenses: g.subsenses.map(glossToForm),
    pictures: (g.pictures || []).map((p) => ({ ...p })),
  }
}

/** A cognate row in the editor; `parent` is the `_key` of the row it sits under. */
export function newCognate(parent = null, language = '') {
  return { _key: key(), parent, language, form: '', gloss: '', url: '', _custom: false }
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
  return {
    kind: entry.kind, headword: entry.headword, forms: entry.forms.join(', '),
    etymology: entry.etymology, etymology_links: entry.etymology_links.map((l) => ({ ...l, derived: l.derived !== false })),
    roots: [...(entry.roots || [])], synonyms: [...(entry.synonyms || [])],
    borrowings: entry.borrowings.map((b) => ({ _key: key(), language: b.language, kind: b.kind })),
    cognates: cognatesToForm(entry.cognates || []),
    see_also: (entry.see_also || []).map((l) => ({ _key: key(), label: l.label, url: l.url, article: l.article || null })),
    updated_at: entry.updated_at, // sent back, so a save over someone else's newer one is refused
    notes: entry.notes, date_added: entry.date_added || '', needs_review: entry.needs_review,
    review_note: entry.review_note,
    parts_of_speech: entry.parts_of_speech.map((p) => ({
      _key: key(), id: p.id, pos: p.pos, gender: p.gender, transitivity: p.transitivity, stem: p.stem,
      inflection_notes: p.inflection_notes, glosses: p.glosses.map(glossToForm),
    })),
  }
}

function cognatesToForm(list) {
  const keys = new Map(list.map((c) => [c.id, key()]))
  return list.map((c) => ({
    _key: keys.get(c.id), parent: c.parent_id ? keys.get(c.parent_id) ?? null : null,
    language: c.language, form: c.form, gloss: c.gloss, url: c.url, _custom: !!c.url,
  }))
}

function glossToPayload(g) {
  return {
    id: g.id, emoji: g.emoji.trim(), text: g.text.trim(), note: g.note, origin: g.origin,
    labels: g.labelsText.split(',').map((s) => s.trim()).filter(Boolean),
    first_period: g.first_period, last_period: g.last_period || null, tags: g.tags,
    date_added: g.date_added || null,
    examples: g.examples.filter((e) => e.text.trim()).map(({ id, text, translation, note }) => ({ id: id ?? null, text, translation, note })),
    pictures: (g.pictures || []).map(({ id, caption, caption_translation }) => ({ id, caption: (caption || '').trim(), translation: (caption_translation || '').trim() })),
    subsenses: g.subsenses.map(glossToPayload),
  }
}

export function toPayload(form, meta) {
  return {
    kind: form.kind, headword: form.headword.trim(), forms: splitForms(form.forms),
    etymology: form.etymology, notes: form.notes,
    etymology_link_ids: form.etymology_links.map((l) => l.id),
    etymology_compare_ids: form.etymology_links.filter((l) => !l.derived).map((l) => l.id),
    root_ids: form.roots.map((r) => r.id),
    synonym_ids: form.synonyms.map((l) => l.id),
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
    base_updated_at: form.updated_at || null,
    date_added: form.date_added || null, needs_review: form.needs_review, review_note: form.review_note,
    parts_of_speech: form.parts_of_speech.map((p) => ({
      id: p.id, pos: p.pos,
      gender: meta.gendered_pos.includes(p.pos) ? p.gender : '',
      transitivity: meta.verbal_pos.includes(p.pos) ? p.transitivity : '',
      stem: meta.stemmed_pos.includes(p.pos) ? p.stem : '',
      inflection_notes: p.inflection_notes, glosses: p.glosses.map(glossToPayload),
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
  return ''
}
