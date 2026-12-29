// Finding emoji by what they show. The data is large, and only loaded once a picker opens.
import { fold } from './floating.js'

const PERSON = /\p{Emoji_Modifier_Base}\uFE0F?/gu
const TONE = /[\u{1F3FB}-\u{1F3FF}]/u
export const TONES = ['', '🏻', '🏼', '🏽', '🏾', '🏿']

/** The emoji with a skin tone ('' or one of TONES): each person in it, but not the hands held between two. */
export function toned(emoji, tone) {
  if (!tone) return emoji
  return emoji.replace(PERSON, (c, at) => (at && emoji[at - 1] === '\u200D' && c.startsWith('🤝') ? c : c.replace('\uFE0F', '') + tone))
}
export const toneOf = (emoji) => emoji.match(TONE)?.[0] || ''

/** The first emoji in a text that has some, written with the keyboard or pasted; else ''. */
export function emojiIn(text) {
  for (const { segment } of new Intl.Segmenter().segment(text)) {
    if (/\p{Extended_Pictographic}|\p{Regional_Indicator}{2}|\u20E3/u.test(segment)) return segment
  }
  return ''
}

/** groups: unicode-emoji-json's data-by-group; keywords: emojilib's { emoji: [word] } → [{ name, emojis: [{ emoji, name, version, tones, words }] }] */
export function emojiIndex(groups, keywords) {
  return groups.map((g) => ({
    name: g.name,
    emojis: g.emojis.map((e) => ({
      emoji: e.emoji,
      name: e.name,
      version: Number(e.emoji_version),
      tones: e.skin_tone_support,
      title: fold(e.name),
      words: [...new Set([e.name, ...(keywords[e.emoji] || [])].flatMap((w) => fold(w).split(/[^\p{L}\p{N}]+/u)).filter(Boolean))],
    })),
  }))
}

// how well an emoji answers one word: by its name, by a word in the name, by a keyword, or by the beginning of one
function score(e, word) {
  if (e.title === word) return 4
  if (!e.words.some((w) => w.startsWith(word))) return 0
  if (!e.words.includes(word)) return 1
  return e.title.split(' ').includes(word) ? 3 : 2
}

/** Emoji that all the words typed are found in, the best first. */
export function searchEmoji(groups, query) {
  const typed = fold(query).split(/[^\p{L}\p{N}]+/u).filter(Boolean)
  if (!typed.length) return []
  const whole = typed.join(' ')
  const found = []
  for (const e of groups.flatMap((g) => g.emojis)) {
    const scores = typed.map((w) => score(e, w))
    if (scores.every(Boolean)) found.push({ e, score: e.title === whole ? 9 : scores.reduce((a, b) => a + b) / scores.length })
  }
  return found.sort((a, b) => b.score - a.score).map((f) => f.e) // (equally good ones stay in order)
}

/** Without what makes no difference to what it shows: skin tones, and the mark of an emoji. */
export const plain = (emoji) => emoji.replace(/[\uFE0F\u{1F3FB}-\u{1F3FF}]/gu, '')

const SMALL_WORDS = new Set('the and for with from into onto one that this who which not used some any her his its their was are has have make made very more'.split(' '))
/** The words of a meaning that say what it is about. */
export const tellingWords = (meaning) => [...new Set(fold(meaning).match(/\p{L}{3,}/gu) || [])].filter((w) => !SMALL_WORDS.has(w)).slice(0, 6)
/** A few emoji for a meaning (“sun, daylight”): those that one of its words names. */
export function suggestEmoji(groups, meaning, limit = 8) {
  const words = tellingWords(meaning)
  const all = groups.flatMap((g) => g.emojis)
  const found = words.flatMap((w) => all.map((e) => ({ e, score: score(e, w) })).filter((f) => f.score > 1).sort((a, b) => b.score - a.score).slice(0, limit))
  return [...new Set(found.sort((a, b) => b.score - a.score).map((f) => f.e))].slice(0, limit)
}

/** Leaves out the emoji newer than this device can draw, which would show as empty boxes. */
export function drawable(groups) {
  const pen = document.createElement('canvas').getContext('2d', { willReadFrequently: true })
  if (!pen) return groups
  pen.canvas.width = pen.canvas.height = 24
  pen.font = '18px sans-serif'
  pen.textBaseline = 'top'
  const draws = (emoji) => {
    pen.clearRect(0, 0, 24, 24)
    pen.fillText(emoji, 0, 0)
    const { data } = pen.getImageData(0, 0, 24, 24)
    for (let i = 0; i < data.length; i += 4) if (Math.max(data[i], data[i + 1], data[i + 2]) > 40) return true // in colour
    return false
  }
  if (!draws('😀')) return groups // no telling here
  const all = groups.flatMap((g) => g.emojis)
  const known = {}
  const canDraw = (version) => (known[version] ??= draws(all.find((e) => e.version === version && [...e.emoji].length === 1)?.emoji || '😀'))
  return groups.map((g) => ({ ...g, emojis: g.emojis.filter((e) => e.version < 13 || canDraw(e.version)) }))
}

let loaded
export function loadEmoji() {
  loaded ??= Promise.all([import('unicode-emoji-json/data-by-group.json'), import('emojilib')])
    .then(([groups, keywords]) => drawable(emojiIndex(groups.default, keywords.default)))
    .catch((e) => { loaded = null; throw e })
  return loaded
}
