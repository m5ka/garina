// Tables with merged cells and headings anywhere, as grammars need them. They are ordinary Markdown
// tables, in which a cell with nothing but
//   <   is part of the cell to its left
//   ^   is part of the cell above it
// and a cell all in **bold** is a heading, of its row or of the columns below it:
//
//   |         | Singular | <        | Plural   | <        |
//   | ------- | -------- | -------- | -------- | -------- |
//   | **Case**| **m.**   | **f.**   | **m.**   | **f.**   |
//   | **nom.**| x        | y        | z        | <        |
//   | **acc.**| ^        | …
//
// Rows of headings right below the first belong to the table's head, so a heading can span them.
// A sign that has no cell to join stays as it is, so that the mistake can be seen (\< and \^ are the signs
// themselves).

const LEFT = '<'
const UP = '^'

/** The contents of a cell that is all in bold, or null. */
function boldOnly(cell) {
  const tokens = cell.tokens.filter((t) => t.type !== 'text' || t.raw.trim())
  return tokens.length === 1 && tokens[0].type === 'strong' ? tokens[0].tokens : null
}

/**
 * A table token of marked → its rows with the cells that remain:
 * { head: [[cell]], body: [[cell]] }, cell: { tokens, align, heading, colspan, rowspan, col }
 */
export function tableCells({ header, rows }) {
  const all = [header, ...rows]
  const width = header.length
  const sign = (r, c) => { const text = all[r][c].text.trim(); return text === LEFT || text === UP ? text : null }
  const bold = all.map((row) => row.map(boldOnly))

  // how many rows belong to the head: below the first, those with headings and nothing else. One
  // only in the first column is the heading of a row still to be filled in, or, across the whole
  // table, of the rows below it.
  let headRows = 1
  while (headRows < all.length) {
    const row = all[headRows]
    const r = headRows
    if (!bold[r].slice(1).some(Boolean) || row.some((cell, c) => !bold[r][c] && !sign(r, c) && cell.text.trim())) break
    headRows++
  }

  const owner = [] // the cell each place of the grid belongs to
  const out = all.map((row, r) => {
    const inHead = r < headRows
    const cells = []
    owner.push(new Array(width).fill(null))
    for (let c = 0; c < width; c++) {
      if (owner[r][c]) continue // part of a cell above
      const mark = sign(r, c)
      const above = mark === UP && r > 0 && r !== headRows ? owner[r - 1][c] : null
      // it can only grow by its whole width
      if (above?.col === c && row.slice(c, c + above.colspan).every((_, i) => sign(r, c + i))) {
        above.rowspan++
        owner[r].fill(above, c, c + above.colspan)
        continue
      }
      const left = mark === LEFT && c > 0 ? owner[r][c - 1] : null
      if (left?.row === r) {
        left.colspan++
        owner[r][c] = left
        continue
      }
      const cell = {
        row: r, col: c, colspan: 1, rowspan: 1, align: row[c].align, empty: !row[c].text.trim(),
        heading: inHead || Boolean(bold[r][c]), tokens: bold[r][c] || row[c].tokens,
      }
      owner[r][c] = cell
      cells.push(cell)
    }
    return cells
  })
  const head = out.slice(0, headRows)
  // Markdown demands a first row, also where there is nothing to say in it
  if (head[0].every((cell) => cell.empty && cell.rowspan === 1)) head.shift()
  return { head, body: out.slice(headRows), width }
}

function cellHtml(cell, width, inHead, words) {
  const { colspan, rowspan, align, empty } = cell
  const span = (colspan > 1 ? ` colspan="${colspan}"` : '') + (rowspan > 1 ? ` rowspan="${rowspan}"` : '')
    + (align ? ` align="${align}"` : '')
  if (!cell.heading || empty) return `<td${span}>${words(cell.tokens)}</td>`
  const ofRow = !inHead && colspan < width && cell.leading
  const scope = ofRow ? (rowspan > 1 ? 'rowgroup' : 'row') : colspan > 1 ? 'colgroup' : 'col'
  return `<th${span} scope="${scope}">${words(cell.tokens)}</th>`
}

/** words: (tokens) => HTML */
export function tableHtml(token, words) {
  const { head, body, width } = tableCells(token)
  const rows = (list, inHead) => list.map((cells) => {
    let leading = true // headings before the first other cell are the row's
    const html = cells.map((cell) => {
      leading &&= cell.heading
      return cellHtml({ ...cell, leading }, width, inHead, words)
    }).join('')
    return `<tr>${html}</tr>\n`
  }).join('')
  return `<table>${head.length ? `<thead>${rows(head, true)}</thead>` : ''}${body.length ? `<tbody>${rows(body, false)}</tbody>` : ''}</table>\n`
}

/** What the form for a new table (TableEditor.vue) offers to begin with: a declension to fill in. */
export const NEW_TABLE = [
  '|          | Singular | <      | Plural | <      |',
  '| -------- | -------- | ------ | ------ | ------ |',
  '| **Case** | **m.**   | **f.** | **m.** | **f.** |',
  '| **nom.** |          |        |        |        |',
  '| **acc.** |          |        |        |        |',
].join('\n')
