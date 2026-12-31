import { sentenceParts } from './sentence.js'

const POS_ABBR = {
  noun: 'n.', adjective: 'adj.', verb: 'v.', adverb: 'adv.', pronoun: 'pron.', determiner: 'det.',
  numeral: 'num.', preposition: 'prep.', postposition: 'postp.', circumposition: 'circump.',
  conjunction: 'conj.', particle: 'part.', interjection: 'interj.', affix: 'affix', phrase: 'phr.',
}
const GENDER_ABBR = { masculine: 'm', feminine: 'f', neuter: 'n', 'masc/fem': 'm/f', variable: 'var.' }
const TRANS_ABBR = { transitive: 'tr.', intransitive: 'intr.', ambitransitive: 'ambitr.', stative: 'stat.' }
const STEM_ABBR = { 'a-stem': 'a', 'i-stem': 'i', 'u-stem': 'u', 'cons stem': 'cons.' }

export const posAbbr = (p) => POS_ABBR[p] || p || '—'
export const genderAbbr = (g) => GENDER_ABBR[g] || g
export const transAbbr = (t) => TRANS_ABBR[t] || t
export const stemAbbr = (s) => STEM_ABBR[s] || s

export function formatYear(y) {
  if (y == null) return 'today'
  return y < 0 ? `${-y} BC` : `${y} AD`
}

export function formatDate(iso, style = 'medium') {
  if (!iso) return ''
  const d = new Date(iso.length === 10 ? iso + 'T00:00:00' : iso)
  return d.toLocaleDateString('en-GB', { dateStyle: style })
}

const SUPERSCRIPTS = '⁰¹²³⁴⁵⁶⁷⁸⁹'
export const superscript = (n) => (n ? String(n).split('').map((d) => SUPERSCRIPTS[d]).join('') : '')

const ABBREVIATION = /(?<![\p{L}\p{N}])(\d?\p{Lu}{2,}(?:\.\p{Lu}+)*)(?![\p{L}\p{N}])/u

/**
 * Split a gloss text for styling: its **bold** and *italics*, and the grammar abbreviations in its
 * [brackets], words all in capitals, as in [kam +DAT] or [+GEN.PL]. Whatever else brackets hold is
 * plain text. → [{ text, grammar, strong, em }]
 */
export function glossParts(text) {
  const marked = sentenceParts(text)
  const parts = []
  let m = 0 // the marked piece we are in, and how much of it is done
  let done = 0
  // the brackets are looked for in the whole text, as marks may stand inside them or around them
  for (const piece of grammarParts(marked.map((p) => p.text).join(''))) {
    let rest = piece.text
    while (rest) {
      const { text: whole, strong, em } = marked[m]
      const t = whole.slice(done, done + rest.length)
      if (t) parts.push({ text: t, grammar: piece.grammar, strong, em })
      rest = rest.slice(t.length)
      done += t.length
      if (done === whole.length) [m, done] = [m + 1, 0]
    }
  }
  return parts
}

function grammarParts(text) {
  const parts = []
  const add = (t, grammar) => {
    if (!t) return
    const last = parts.at(-1)
    if (last && !last.grammar && !grammar) last.text += t
    else parts.push({ text: t, grammar })
  }
  for (const piece of text.split(/(\[[^\]]*\])/)) {
    if (piece.startsWith('[') && piece.endsWith(']')) piece.split(ABBREVIATION).forEach((t, i) => add(t, i % 2 === 1))
    else add(piece, false)
  }
  return parts
}

/** “eti-” → prefix, “-tis” → suffix (affix entries); hyphens at both ends → infix. */
export function affixType(headword) {
  const h = (headword || '').trim()
  const pre = h.endsWith('-')
  const suf = h.startsWith('-')
  if (pre && suf) return 'infix'
  if (pre) return 'prefix'
  if (suf) return 'suffix'
  return 'affix'
}

const POS_PLURAL = { noun: 'nouns', adjective: 'adjectives', verb: 'verbs', adverb: 'adverbs', numeral: 'numerals' }
/** What an affix forms: “noun” → “forms nouns”. */
export const formsWhat = (pos) => (pos ? `forms ${POS_PLURAL[pos] || pos + 's'}` : '')

/** “-is, -i, -{t,d}am” → ['-is', '-i', '-{t,d}am']: commas inside braces don't separate. */
export function splitForms(text) {
  return (text || '').split(/,\s*(?![^{]*\})|\n/).map((f) => f.trim()).filter(Boolean)
}
