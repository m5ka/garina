// Wiktionary links for cognates (and words named in etymologies). The server builds the links that are shown on entry pages
// (dictionary/cognates.py); this copy previews them in the editor before saving.
const WIKTIONARY = 'https://en.wiktionary.org/wiki/'
const LENGTH_MARKS = /[̄̆]/g // combining macron, breve
// left out of titles in every language: Arabic harakat, Hebrew points
const SCRIPT_MARKS = /[\u0591-\u05BD\u05BF\u05C1\u05C2\u05C4\u05C5\u05C7\u064B-\u065F\u0670]/g
const STRESS_UNMARKED = new Set(['Russian', 'Ukrainian', 'Belarusian', 'Rusyn']) // сове́т → совет
const STRESS_MARKS = /[\u0301\u0300]/g
const NOT_ON_WIKTIONARY = new Set(['substrate', 'sbstr', 'unknown'])

/** “proto-celtic” → “Proto-Celtic”; a name with capitals stays as it is. */
export function titleName(name) {
  const n = String(name || '').trim()
  if (n !== n.toLowerCase()) return n
  return n.replace(/(^|[\s-])(\p{L})/gu, (_, sep, ch) => sep + ch.toUpperCase())
}

const pageTitle = (text) => encodeURIComponent(text.replace(/ /g, '_'))

/** `language`: { link_name, strip_marks } from the Languages list, or just a typed name. */
export function wiktionaryUrl(language, form) {
  const typed = typeof language === 'string'
  // the server's link_name is empty for a source that is not a language (substrate)
  const lang = typed
    ? (NOT_ON_WIKTIONARY.has(language.trim().toLowerCase()) ? '' : titleName(language))
    : language.link_name ?? titleName(language.name)
  const strip = typed ? false : language.strip_marks
  let word = String(form || '').replace(/\s+/g, ' ').trim()
  const reconstructed = word.startsWith('*') || lang.toLowerCase().startsWith('proto-')
  word = word.replace(/^\*+/, '').trim().replace(SCRIPT_MARKS, '')
  if (strip) word = word.normalize('NFD').replace(LENGTH_MARKS, '').normalize('NFC')
  if (STRESS_UNMARKED.has(lang)) word = word.normalize('NFD').replace(STRESS_MARKS, '').normalize('NFC')
  if (!word || !lang) return ''
  return reconstructed
    ? `${WIKTIONARY}Reconstruction:${pageTitle(lang)}/${pageTitle(word)}`
    : `${WIKTIONARY}${pageTitle(word)}#${pageTitle(lang)}`
}

/** Only web addresses are linked (never javascript: and the like). */
export function safeUrl(url) {
  const u = String(url || '').trim()
  return /^https?:\/\/\S+$/i.test(u) ? u : ''
}
