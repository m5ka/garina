/**
 * Transliterate an Oderian word into the Etruscan (Old Italic) alphabet: “rasnas”.
 *
 * A deliberately simple first version: one letter per letter, long vowels are
 * written with a following colon (ā → 𐌀:). Kept in one place so the rules can
 * be refined later.
 */
const LETTERS = {
  a: '𐌀', b: '𐌁', c: '𐌂', d: '𐌃', e: '𐌄', f: '𐌘', g: '𐌗', h: '𐌇',
  i: '𐌉', j: '𐌉', k: '𐌊', l: '𐌋', m: '𐌌', n: '𐌍', o: '𐌏', p: '𐌐',
  q: '𐌒', r: '𐌓', s: '𐌔', t: '𐌕', u: '𐌖', w: '𐌖', v: '𐌅', x: '𐌗',
  z: '𐌆',
}
const LONG_MARK = ':'

export function toRasnas(word) {
  let out = ''
  for (const ch of (word || '').normalize('NFD').toLowerCase()) {
    if (ch === '̄') {
      out += LONG_MARK // combining macron → length mark
    } else if (LETTERS[ch]) {
      out += LETTERS[ch]
    } else if (/\p{M}/u.test(ch)) {
      // drop other diacritics
    } else {
      out += ch
    }
  }
  return out
}
