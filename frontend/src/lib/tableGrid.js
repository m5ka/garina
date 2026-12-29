// The tables of an article as the form for them (TableEditor.vue) works on them: finding them in the
// Markdown, reading, changing and writing them. How merged cells and headings are written is told in table.js.
//
// A grid is { aligns: [null | 'left' | 'center' | 'right'], rows: [[{ text, heading }]], merges: [{ r, c, h, w }] }.
// Every place has a cell; of those joined in a merge only the first has a text. Nothing here changes a
// grid: every function returns a new one, so the form can go back to an earlier one.
// A range is { r, c, h, w } too.
import { Lexer, Marked } from 'marked'
import { infoboxStart, readInfobox } from './infobox.js'
import { scripts } from './scripts.js'
import { tableCells } from './table.js'

const infobox = {
  name: 'infobox',
  level: 'block',
  start: infoboxStart,
  tokenizer(src) {
    const box = readInfobox(src)
    return box ? { type: 'infobox', raw: box.raw } : undefined
  },
}
const { defaults } = new Marked({ breaks: true, gfm: true, extensions: [infobox, ...scripts] })

/** The tables of an article → [{ from, to }]. Not those within a list or quotation. */
export function findTables(text) {
  const out = []
  let from = 0
  for (const { type, raw } of new Lexer(defaults).blockTokens(text, [])) {
    if (type === 'table') out.push({ from, to: from + raw.trimEnd().length })
    from += raw.length
  }
  return out
}

const blank = (heading = false) => ({ text: '', heading })
const range = (n) => Array.from({ length: n }, (_, i) => i)

export function emptyGrid(height, width) {
  return { aligns: range(width).map(() => null), rows: range(height).map((r) => range(width).map(() => blank(r === 0))), merges: [] }
}
export const isEmpty = (grid) => grid.rows.every((row) => row.every((cell) => !cell.text.trim()))

// --- reading and writing

/** What a text all in bold says, or null. */
function insideBold(tokens) {
  const own = tokens.filter((t) => t.type !== 'text' || t.raw.trim())
  return own.length === 1 && own[0].type === 'strong' ? own[0].text : null
}

/** The table a piece of Markdown begins with → grid, or null */
export function readTable(markdown) {
  const token = new Lexer(defaults).lex(markdown.trim())[0]
  if (token?.type !== 'table') return null
  const { head, body } = tableCells(token)
  const all = [token.header, ...token.rows]
  const rows = all.map((row, r) => row.map(() => blank(r === 0)))
  const merges = []
  for (const cell of [...head, ...body].flat()) {
    const { text, tokens } = all[cell.row][cell.col]
    const bold = insideBold(tokens)
    const words = (bold ?? text).trim().replace(/[ \t]*<br\s*\/?>[ \t]*/gi, '\n')
    rows[cell.row][cell.col] = { text: /^\\[<^]$/.test(words) ? words[1] : words, heading: cell.row === 0 || bold !== null }
    if (cell.rowspan > 1 || cell.colspan > 1) merges.push({ r: cell.row, c: cell.col, h: cell.rowspan, w: cell.colspan })
  }
  return { aligns: token.header.map((cell) => cell.align || null), rows, merges }
}

function cellMarkdown({ text, heading }, r) {
  const words = text.trim().replace(/\s*\n\s*/g, '<br>').replace(/\s+/g, ' ').replace(/\\*\|/g, '\\|')
  if (!words) return ''
  if (r === 0 || !heading) return /^[<^]$/.test(words) ? `\\${words}` : words
  // “**” does not go around every text with stars of its own
  const whole = (s) => insideBold(new Lexer(defaults).inlineTokens(s.replace(/\\\|/g, '|'))) === words.replace(/\\\|/g, '|')
  return [`**${words}**`, `__${words}__`].find(whole) || `**${words}**`
}

const MAX_PAD = 32 // a longer text does not make its whole column as wide
export function writeTable(grid) {
  const cells = grid.rows.map((row, r) => row.map((cell, c) => {
    const merge = mergeAt(grid, r, c)
    if (merge && (merge.r !== r || merge.c !== c)) return merge.r === r ? '<' : '^'
    return cellMarkdown(cell, r)
  }))
  const size = (s) => [...s].length
  const widths = grid.aligns.map((_, c) => Math.max(3, ...cells.map((row) => size(row[c])).filter((n) => n <= MAX_PAD)))
  const line = (row) => `| ${row.map((s, c) => s + ' '.repeat(Math.max(0, widths[c] - size(s)))).join(' | ')} |`
  const rule = grid.aligns.map((align, c) => {
    const left = align === 'left' || align === 'center' ? ':' : ''
    const right = align === 'right' || align === 'center' ? ':' : ''
    return left + '-'.repeat(widths[c] - left.length - right.length) + right
  })
  return [line(cells[0]), line(rule), ...cells.slice(1).map(line)].join('\n')
}

/** Whether all merges can be written: one cannot reach from the rows of the table's head into those below. */
export function mergesHold(grid) {
  const key = ({ merges }) => merges.map(({ r, c, h, w }) => [r, c, h, w].join()).sort().join(' ')
  if (!grid.merges.length) return true
  // (a first row with nothing in it is not shown, nor are its merges)
  const filled = { ...grid, rows: grid.rows.map((row, r) => (r ? row : row.map((cell) => ({ ...cell, text: cell.text.trim() || 'x' })))) }
  return key(readTable(writeTable(filled))) === key(grid)
}

// --- ranges and merges

const overlap = (a, b) => a.r < b.r + b.h && b.r < a.r + a.h && a.c < b.c + b.w && b.c < a.c + a.w
export const inRange = (area, r, c) => overlap(area, { r, c, h: 1, w: 1 })

export const mergeAt = (grid, r, c) => grid.merges.find((m) => inRange(m, r, c)) || null

/** The range from one place to another, with the whole of every merge it touches. */
export function rangeBetween(grid, a, b) {
  let r = Math.min(a.r, b.r)
  let c = Math.min(a.c, b.c)
  let bottom = Math.max(a.r, b.r) + 1
  let right = Math.max(a.c, b.c) + 1
  for (let grown = true; grown;) {
    grown = false
    for (const m of grid.merges) {
      if (!overlap(m, { r, c, h: bottom - r, w: right - c })) continue
      if (m.r >= r && m.c >= c && m.r + m.h <= bottom && m.c + m.w <= right) continue
      r = Math.min(r, m.r)
      c = Math.min(c, m.c)
      bottom = Math.max(bottom, m.r + m.h)
      right = Math.max(right, m.c + m.w)
      grown = true
    }
  }
  return { r, c, h: bottom - r, w: right - c }
}

const mapCells = (grid, change) => ({ ...grid, rows: grid.rows.map((row, r) => row.map((cell, c) => change(cell, r, c))) })
const mapRange = (grid, area, change) => mapCells(grid, (cell, r, c) => (inRange(area, r, c) ? change(cell, r, c) : cell))

export const setText = (grid, r, c, text) => mapRange(grid, { r, c, h: 1, w: 1 }, (cell) => ({ ...cell, text }))
export const clearRange = (grid, area) => mapRange(grid, area, (cell) => ({ ...cell, text: '' }))
export const setHeading = (grid, area, heading) => mapRange(grid, area, (cell, r) => ({ ...cell, heading: r === 0 || heading }))
export const setAlign = (grid, { c, w }, align) => ({ ...grid, aligns: grid.aligns.map((a, i) => (i >= c && i < c + w ? align : a)) })

/** Make a range one cell, with the texts of all. */
export function mergeRange(grid, area) {
  const text = grid.rows.slice(area.r, area.r + area.h).flatMap((row) => row.slice(area.c, area.c + area.w))
    .map((cell) => cell.text.trim()).filter(Boolean).join(' ')
  const { heading } = grid.rows[area.r][area.c]
  const joined = mapRange(grid, area, (_, r, c) => (r === area.r && c === area.c ? { text, heading } : { text: '', heading }))
  return { ...joined, merges: [...grid.merges.filter((m) => !overlap(m, area)), { r: area.r, c: area.c, h: area.h, w: area.w }] }
}
export const splitRange = (grid, area) => ({ ...grid, merges: grid.merges.filter((m) => !overlap(m, area)) })

// --- rows and columns. Those for columns are those for rows of the table turned on its side.

const turnRange = ({ r, c, h, w }) => ({ r: c, c: r, h: w, w: h })
const turn = (grid) => ({
  ...grid, rows: grid.rows[0].map((_, c) => grid.rows.map((row) => row[c])), merges: grid.merges.map(turnRange),
})
/** The first row's cells are always headings, wherever they came from. */
const headed = (grid) => mapCells(grid, (cell, r) => (r === 0 && !cell.heading ? { ...cell, heading: true } : cell))

function withRow(grid, at) {
  // its headings are those of a row beside it, unless that has nothing else
  const like = [grid.rows[at - 1], grid.rows[at]].find((row) => row?.some((cell) => !cell.heading))
  const row = grid.rows[0].map((_, c) => blank(Boolean(like?.[c].heading)))
  return {
    ...grid,
    rows: grid.rows.toSpliced(at, 0, row),
    merges: grid.merges.map((m) => (m.r >= at ? { ...m, r: m.r + 1 } : m.r + m.h > at ? { ...m, h: m.h + 1 } : m)),
  }
}
function withoutRow(grid, at) {
  if (grid.rows.length === 1) return grid
  const rows = grid.rows.map((row) => [...row])
  // the text of a merge that begins here goes to what is left of it
  for (const m of grid.merges) if (m.r === at && m.h > 1) rows[at + 1][m.c] = rows[at][m.c]
  rows.splice(at, 1)
  const merges = grid.merges
    .map((m) => (m.r > at ? { ...m, r: m.r - 1 } : m.r + m.h > at ? { ...m, h: m.h - 1 } : m))
    .filter((m) => m.h && m.h * m.w > 1)
  return { ...grid, rows, merges }
}
/** null: a merge holds the row in its place */
function withRowMoved(grid, at, by) {
  const to = at + by
  if (to < 0 || to >= grid.rows.length) return null
  const has = (m, r) => r >= m.r && r < m.r + m.h
  if (grid.merges.some((m) => m.h > 1 && has(m, at) !== has(m, to))) return null
  const rows = grid.rows.map((row) => [...row])
  grid.rows[at].forEach((cell, c) => {
    if (grid.merges.some((m) => m.h > 1 && has(m, at) && c >= m.c && c < m.c + m.w)) return // part of both rows
    rows[at][c] = grid.rows[to][c]
    rows[to][c] = cell
  })
  const merges = grid.merges.map((m) => (m.h > 1 ? m : m.r === at ? { ...m, r: to } : m.r === to ? { ...m, r: at } : m))
  return { ...grid, rows, merges }
}

export const insertRow = (grid, at) => headed(withRow(grid, at))
export const removeRow = (grid, at) => headed(withoutRow(grid, at))
export function moveRow(grid, at, by) {
  const moved = withRowMoved(grid, at, by)
  return moved && headed(moved)
}
export const insertColumn = (grid, at) => headed({ ...turn(withRow(turn(grid), at)), aligns: grid.aligns.toSpliced(at, 0, null) })
export function removeColumn(grid, at) {
  return grid.aligns.length === 1 ? grid : { ...turn(withoutRow(turn(grid), at)), aligns: grid.aligns.toSpliced(at, 1) }
}
export function moveColumn(grid, at, by) {
  const moved = withRowMoved(turn(grid), at, by)
  if (!moved) return null
  const aligns = [...grid.aligns]
  aligns[at] = grid.aligns[at + by]
  aligns[at + by] = grid.aligns[at]
  return { ...turn(moved), aligns }
}

// --- to and from spreadsheets, which copy cells as lines of texts with tabs between them

/** Texts copied from a spreadsheet → [[text]]. A text with tabs, lines or quotes is in quotes. */
export function readCells(copied) {
  const text = copied.replace(/\r\n?/g, '\n').replace(/\n$/, '')
  const rows = [[]]
  const CELL = /(?:"((?:[^"]|"")*)"(?=[\t\n]|$)|([^\t\n]*))([\t\n]|$)/y
  for (;;) {
    const [, quoted, plain, end] = CELL.exec(text)
    rows.at(-1).push((quoted?.replace(/""/g, '"') ?? plain).trim())
    if (!end) return rows
    if (end === '\n') rows.push([])
  }
}
export function writeCells(grid, { r, c, h, w }) {
  const quote = (s) => (/[\t\n"]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s)
  return grid.rows.slice(r, r + h).map((row) => row.slice(c, c + w).map((cell) => quote(cell.text)).join('\t')).join('\n')
}

/** Put texts in the cells from a place on. The table grows if need be; merges in their way are undone. */
export function fillCells(grid, r, c, texts) {
  const area = { r, c, h: texts.length, w: Math.max(...texts.map((row) => row.length)) }
  let out = grid
  while (out.rows.length < r + area.h) out = insertRow(out, out.rows.length)
  while (out.aligns.length < c + area.w) out = insertColumn(out, out.aligns.length)
  return mapRange(splitRange(out, area), area, (cell, y, x) => ({ ...cell, text: texts[y - r][x - c] ?? '' }))
}
