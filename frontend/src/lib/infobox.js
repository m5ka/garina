// Infoboxes as they are written in an article's Markdown: finding, reading and writing them.
//   :::infobox Urdia                              its heading (left out: the article's title)
//   ![The harbour](picture:3)                     a picture as wide as the box
//   ![Arms](picture:4) ![Flag](picture:5)         pictures side by side
//   ## Geography                                  a subheading
//   Capital: [bāgs](/entry/12)                    a label and its value;
//     another line of the value                   indented lines go on with the one above
//   Any other line is text across the box.
//   :::
// (backend/wiki/text.py knows where they begin and end, too.)
import { linkAt, pictureId, pictureMarkdown } from './mdlink.js'

const OPEN = /^:::[ \t]*infobox(?:[ \t]+([^\n]*))?(?=\n|$)/i
const CLOSE = /\n:::[ \t]*(?=\n|$)/g
const FENCE = /^ {0,3}(`{3,}|~{3,})/

/** The infobox `text` starts with → { raw, title, rows }, or null (also if it is never closed). */
export function readInfobox(text) {
  const open = OPEN.exec(text)
  if (!open) return null
  CLOSE.lastIndex = open[0].length
  const close = CLOSE.exec(text)
  if (!close) return null
  return {
    raw: text.slice(0, close.index + close[0].length),
    title: (open[1] || '').trim(),
    rows: readRows(text.slice(open[0].length, close.index)),
  }
}

/** Where an infobox may start, for the Markdown parser: it ends the paragraph above it. */
export function infoboxStart(text) {
  return /(?<=\n):::[ \t]*infobox(?=[ \t\n]|$)/i.exec(text)?.index
}

/** All infoboxes of an article → [{ from, to, title, rows }] */
export function findInfoboxes(text) {
  const out = []
  let fence = ''
  let from = 0
  while (from <= text.length) {
    const end = text.indexOf('\n', from)
    const line = text.slice(from, end < 0 ? text.length : end)
    const mark = FENCE.exec(line)?.[1]
    if (fence) {
      if (mark?.startsWith(fence)) fence = ''
    } else if (mark) {
      fence = mark
    } else if (OPEN.test(line)) {
      const box = readInfobox(text.slice(from))
      if (!box) break // nothing closes it, nor any after it
      out.push({ from, to: from + box.raw.length, title: box.title, rows: box.rows })
      from += box.raw.length + 1
      continue
    }
    if (end < 0) break
    from = end + 1
  }
  return out
}

/** Where a line's label ends: its first “: ” outside a link's brackets (-1: it has no label). */
function labelEnd(line) {
  let depth = 0
  for (let i = 0; i < line.length; i++) {
    const c = line[i]
    if (c === '\\') i++
    else if (c === '[') depth++
    else if (c === ']') depth = Math.max(0, depth - 1)
    else if (c === ':' && !depth && i && /^(\s|$)/.test(line.slice(i + 1, i + 2))) return i
  }
  return -1
}

/** The library pictures of a line with nothing else on it → [{ id, caption }], or null */
function onlyPictures(line) {
  const pictures = []
  for (let at = 0; at < line.length;) {
    if (/\s/.test(line[at])) { at++; continue }
    const link = line[at] === '!' ? linkAt(line.slice(at), 0) : null
    const id = link?.picture && link.from === 0 && pictureId(link.href)
    if (!id) return null
    pictures.push({ id, caption: link.text })
    at += link.to
  }
  return pictures.length ? pictures : null
}

const unescape = (s) => s.replace(/^\\(?=#{1,6}\s|:::)/, '').replace(/\\:/g, ':')

/** → [{ type: 'property', label, value } | { type: 'heading' | 'text', text } | { type: 'pictures', pictures }] */
function readRows(text) {
  const rows = []
  let last = null // the property or text that an indented line goes on with
  for (const line of text.split('\n')) {
    const words = line.trim()
    if (!words) continue
    if (last && /^(\s{2}|\t)/.test(line)) {
      const key = last.type === 'property' ? 'value' : 'text'
      last[key] += (last[key] && '\n') + words
      continue
    }
    last = null
    const heading = /^#{1,6}\s+(.+)$/.exec(words)
    const pictures = !heading && onlyPictures(words)
    if (heading) rows.push({ type: 'heading', text: heading[1] })
    else if (pictures) rows.push({ type: 'pictures', pictures })
    else {
      const end = labelEnd(words)
      last = end < 0 ? { type: 'text', text: unescape(words) }
        : { type: 'property', label: unescape(words.slice(0, end).trim()), value: words.slice(end + 1).trim() }
      rows.push(last)
    }
  }
  return rows
}

const oneLine = (s) => s.replace(/\s+/g, ' ').trim()
const linesOf = (s) => s.split('\n').map((l) => l.trim()).filter(Boolean)
const escapeStart = (s) => s.replace(/^(?=#{1,6}\s|:::)/, '\\')

function writeRow(row) {
  if (row.type === 'heading') return oneLine(row.text) && `## ${oneLine(row.text)}`
  if (row.type === 'pictures') return row.pictures.map((p) => pictureMarkdown(p.id, p.caption)).join(' ')
  const label = row.type === 'property' ? oneLine(row.label) : ''
  const value = linesOf(row.type === 'property' ? row.value : row.text)
  if (label) return [`${escapeStart(label.replace(/:(?=\s|$)/g, '\\:'))}: ${value[0] || ''}`.trimEnd(), ...value.slice(1).map((l) => `  ${l}`)].join('\n')
  if (!value.length) return ''
  const end = labelEnd(value[0])
  const first = end < 0 ? value[0] : `${value[0].slice(0, end)}\\${value[0].slice(end)}`
  return [escapeStart(first), ...value.slice(1).map((l) => `  ${l}`)].join('\n')
}

/** The Markdown of an infobox ('' if there is nothing in it). Rows left empty are left out. */
export function infoboxMarkdown({ title = '', rows = [] }) {
  const written = rows.map(writeRow).filter(Boolean)
  if (!written.length && !oneLine(title)) return ''
  return [`:::infobox ${oneLine(title)}`.trimEnd(), ...written, ':::'].join('\n')
}
