// Example sentences, citations and their translations: plain text, but for **bold** and *italics*,
// normally to point out the entry's word in them.
import { Marked } from 'marked'

// Everything else Markdown knows is left as typed: an inscription may have <a>bc or [ab](c) in it,
// and a passage's line breaks are kept. (A tokenizer that returns nothing finds nothing.)
const nothing = () => undefined
const sentences = new Marked({
  tokenizer: {
    tag: nothing, link: nothing, reflink: nothing, codespan: nothing, br: nothing, del: nothing, autolink: nothing, url: nothing,
  },
})
/** → HTML; to show it, use renderSentence in markdown.js */
export const sentenceHtml = (text) => (text ? sentences.parseInline(text) : '')

const WORD = /[\p{L}\p{M}\p{N}'’-]/u

/**
 * Make the selected part of a text bold (mark “**”) or italic (“*”), or undo that; with nothing
 * selected, the word at the cursor. → the part to replace, with what, and what is then selected.
 */
export function toggleMark(text, start, end, mark) {
  if (start === end) {
    while (start > 0 && WORD.test(text[start - 1])) start--
    while (end < text.length && WORD.test(text[end])) end++
  } else {
    // marks go right beside the words, or they are none
    while (start < end && /[\s*]/.test(text[start])) start++
    while (end > start && /[\s*]/.test(text[end - 1])) end--
  }
  const words = text.slice(start, end)
  let stars = 0
  while (stars < 3 && text[start - stars - 1] === '*' && text[end + stars] === '*') stars++
  const has = mark === '**' ? stars >= 2 : stars % 2 === 1
  const after = stars + (has ? -mark.length : mark.length)
  const from = start - stars
  return {
    from, to: end + stars, insert: '*'.repeat(after) + words + '*'.repeat(after),
    start: from + after, end: from + after + words.length,
  }
}

/** Ctrl+B and Ctrl+I in a text field: @keydown="markKeys" */
export function markKeys(e) {
  if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey) return
  const mark = { b: '**', i: '*' }[e.key.toLowerCase()]
  if (!mark) return
  e.preventDefault()
  const field = e.target
  const t = toggleMark(field.value, field.selectionStart, field.selectionEnd, mark)
  field.setSelectionRange(t.from, t.to)
  // typed rather than set, so that Ctrl+Z undoes it and v-model hears of it
  document.execCommand('insertText', false, t.insert)
  field.setSelectionRange(t.start, t.end)
}
