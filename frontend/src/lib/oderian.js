// Oderian words in another spelling than the one they are stored in, normally the classical one
// (macrons, w and j, f): this is only how they are shown. What an editor types is saved as it is,
// but with macrons for acutes (backend/dictionary/spelling.py).

export const ORTHOGRAPHIES = ['classical', 'medieval']
export const REFLEXES = ['f', 'p'] // of Proto-Indo-European *p

const MEDIEVAL = { w: 'u', W: 'U', j: 'i', J: 'I', '\u0304': '\u0301' }

/** A text that is all Oderian, in the spelling chosen: wādjas → uádias, fātar → pātar. */
export function respell(text, { orthography = 'classical', reflex = 'f' } = {}) {
  let out = String(text ?? '')
  if (reflex === 'p') out = out.replace(/f/g, 'p').replace(/F/g, 'P')
  if (orthography === 'medieval') out = out.normalize('NFD').replace(/[wj\u0304]/gi, (c) => MEDIEVAL[c]).normalize('NFC')
  return out
}

/** What is stored of what an editor types: macrons for acutes, fátar → fātar; anything else stays,
 * a p too. Keep in step with `classical` in backend/dictionary/spelling.py. */
export function classical(text) {
  return String(text ?? '').normalize('NFD').replace(/([aeiouyv])\u0301/gi, '$1\u0304').normalize('NFC')
}

const LETTERS = /[\p{L}\p{M}]+/gu

// English in the notes on irregular forms. Keep in step with backend/dictionary/spelling.py.
const GRAMMAR_WORDS = new Set(`
  affix comparative deponent feminine first for form formed forms frequentative from future if
  imperative imperfect infinitive infix of optative participle passive past perfect person plural
  pluperfect possessive prefix preposition present preterite pronoun suffix superlative supine
  weak with without word words
`.trim().split(/\s+/))

/** Notes on irregular forms (“pl. fatres”): Oderian, but for grammar terms and abbreviations. */
export function respellForms(text, spelling) {
  return String(text ?? '').replace(LETTERS, (w, at, all) =>
    (all[at + w.length] === '.' || GRAMMAR_WORDS.has(w.toLowerCase()) ? w : respell(w, spelling)))
}

/** What a link to an entry says, which may be English: only the entry's own words (its
 * `spellings`, with or without a capital) are respelled. */
export function respellWords(text, spellings, spelling) {
  if (!spellings?.length) return text
  return text.replace(/-?[\p{L}\p{M}]+-?/gu, (w) =>
    (spellings.includes(w) || spellings.includes(w.toLowerCase()) ? respell(w, spelling) : w))
}
