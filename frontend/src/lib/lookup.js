// Which selected text can be looked up as a word (WordLookup.vue).

// letters, and single hyphens or apostrophes between them (ne-gnāmi)
const WORD = /^\p{L}\p{M}*(?:[-‐’']?\p{L}\p{M}*)*$/u
const AROUND = /^[\s\p{P}]+|[\s\p{P}]+$/gu // selected along with it: “bāgs, ”

/** The word that a selection is, or '' if it is anything else: several words, a number, a formula. */
export function selectedWord(text) {
  const word = String(text ?? '').replace(/\u00ad/g, '').replace(AROUND, '')
  return word.length <= 120 && WORD.test(word) ? word.normalize('NFC') : ''
}
