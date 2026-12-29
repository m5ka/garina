import { test } from 'node:test'
import assert from 'node:assert/strict'
import { articleHtml } from './article.js'
import { NEW_TABLE } from './table.js'
import {
  clearRange, emptyGrid, fillCells, findTables, insertColumn, insertRow, mergeAt, mergeRange, mergesHold, moveColumn, moveRow,
  rangeBetween, readCells, readTable, removeColumn, removeRow, setAlign, setHeading, setText, splitRange, writeCells, writeTable,
} from './tableGrid.js'

const lines = (...l) => l.join('\n')
const texts = (grid) => grid.rows.map((row) => row.map((cell) => cell.text))
const html = (markdown) => articleHtml(markdown).html

test('finds the tables of an article, and only those', () => {
  const table = '| a | b |\n|---|---|\n| 1 | 2 |'
  const text = `Words\n${table}\n\n\`\`\`\n${table}\n\`\`\`\n\n:::infobox X\nA: | b |\n:::\n\n| not | one |\n\na | b\n--|--\n1 | 2\n`
  assert.deepEqual(findTables(text).map(({ from, to }) => text.slice(from, to)), [table, 'a | b\n--|--\n1 | 2'])
  assert.deepEqual(findTables(''), [])
})

test('a table comes back as it was', () => {
  assert.equal(writeTable(readTable(NEW_TABLE)), NEW_TABLE)
  const table = lines(
    '| a        |  b  |   c |', '| :------- | :-: | --: |', '| x\\|y     | \\<  | \\^  |', '| **h~2~** | *i* | <   |', '| ^        | ^   | ^   |')
  const grid = readTable(table)
  assert.deepEqual(grid.aligns, ['left', 'center', 'right'])
  assert.deepEqual(texts(grid), [['a', 'b', 'c'], ['x|y', '<', '^'], ['h~2~', '*i*', ''], ['', '', '']])
  assert.deepEqual(grid.merges, [{ r: 2, c: 0, h: 2, w: 1 }, { r: 2, c: 1, h: 2, w: 2 }])
  assert.equal(html(writeTable(grid)), html(table))
})

test('what is typed in a cell stays in it', () => {
  for (const text of ['a|b', '<', '^', '*x*', '**x** y', '*a* and *b*', 'a **b** c', '_x_', '[bāgs](/entry/1)', 'one\ntwo']) {
    for (const heading of [false, true]) {
      const grid = setHeading(setText(emptyGrid(2, 2), 1, 1, text), { r: 1, c: 1, h: 1, w: 1 }, heading)
      const back = readTable(writeTable(grid))
      assert.deepEqual(back.rows[1][1], { text, heading }, `${text} ${heading}`)
      assert.equal(back.aligns.length, 2)
    }
  }
  // the bar may already be escaped, as Markdown wants it
  assert.equal(readTable(writeTable(setText(emptyGrid(2, 1), 1, 0, 'a\\|b'))).rows[1][0].text, 'a|b')
})

test('merging and splitting', () => {
  let grid = fillCells(emptyGrid(3, 3), 1, 0, [['a', 'b', 'c'], ['d', '', 'f']])
  grid = mergeRange(grid, { r: 1, c: 0, h: 2, w: 2 })
  assert.equal(grid.rows[1][0].text, 'a b d')
  assert.match(html(writeTable(grid)), /<td colspan="2" rowspan="2">a b d<\/td><td>c<\/td>/)
  assert.deepEqual(rangeBetween(grid, { r: 2, c: 1 }, { r: 2, c: 2 }), { r: 1, c: 0, h: 2, w: 3 })
  assert.equal(splitRange(grid, { r: 2, c: 1, h: 1, w: 1 }).merges.length, 0)
})

test('a merge cannot reach from the head into the rows below', () => {
  const grid = mergeRange(emptyGrid(3, 2), { r: 0, c: 0, h: 2, w: 1 })
  assert.equal(mergesHold(grid), false)
  assert.equal(mergesHold(setText(setHeading(grid, { r: 1, c: 1, h: 1, w: 1 }, true), 1, 1, 'm.')), true)
  assert.equal(mergesHold(mergeRange(emptyGrid(3, 2), { r: 0, c: 0, h: 1, w: 2 })), true)
})

test('rows and columns come and go, and merges with them', () => {
  const grid = readTable(NEW_TABLE)
  // within “Singular” it grows, beside it it does not
  assert.deepEqual(mergeAt(insertColumn(grid, 2), 0, 1), { r: 0, c: 1, h: 1, w: 3 })
  assert.deepEqual(mergeAt(insertColumn(grid, 1), 0, 2), { r: 0, c: 2, h: 1, w: 2 })
  // its text stays when its first column goes; one column is no merge
  const less = removeColumn(grid, 1)
  assert.equal(less.rows[0][1].text, 'Singular')
  assert.equal(mergeAt(less, 0, 1), null)
  // a new row has the headings of its neighbours, but is not all headings
  assert.deepEqual(insertRow(grid, 4).rows[4].map((cell) => cell.heading), [true, false, false, false, false])
  assert.deepEqual(insertRow(grid, 2).rows[2].map((cell) => cell.heading), [true, false, false, false, false])
  assert.deepEqual(insertRow(emptyGrid(1, 2), 1).rows[1].map((cell) => cell.heading), [false, false])
  assert.equal(removeRow(emptyGrid(1, 1), 0).rows.length, 1)
  assert.equal(removeRow(grid, 0).rows[0][0].text, 'Case')
})

test('moving rows and columns', () => {
  const grid = setAlign(readTable(NEW_TABLE), { c: 1, w: 1 }, 'right')
  assert.equal(moveColumn(grid, 1, -1), null) // it would tear “Singular” apart
  const moved = moveColumn(grid, 1, 1)
  assert.deepEqual(moved.rows[1].map((cell) => cell.text), ['Case', 'f.', 'm.', 'm.', 'f.'])
  assert.equal(moved.rows[0][1].text, 'Singular')
  assert.deepEqual(moved.aligns, [null, null, 'right', null, null])
  assert.equal(moveRow(grid, 3, -1).rows[2][0].text, 'acc.')
  assert.equal(moveRow(grid, 0, -1), null)
  assert.deepEqual(moveRow(grid, 0, 1).merges.map((m) => m.r), [1, 1])
})

test('cells of a spreadsheet', () => {
  assert.deepEqual(readCells('a\tb\r\n"x\ny"\t"say ""hi"""\r\n'), [['a', 'b'], ['x\ny', 'say "hi"']])
  assert.deepEqual(readCells('"a" b\t\n\tc'), [['"a" b', ''], ['', 'c']])
  const grid = fillCells(emptyGrid(2, 2), 1, 1, [['1', '2\n3'], ['"4"']])
  assert.deepEqual(texts(grid), [['', '', ''], ['', '1', '2\n3'], ['', '"4"', '']])
  const area = { r: 1, c: 1, h: 2, w: 2 }
  assert.deepEqual(readCells(writeCells(grid, area)), [['1', '2\n3'], ['"4"', '']])
  assert.deepEqual(texts(clearRange(grid, area)).flat().join(''), '')
})

test('no change breaks a table', () => {
  let seed = 11
  const next = (n) => (seed = (seed * 1103515245 + 12345) % 2147483648) % n
  let grid = readTable(NEW_TABLE)
  for (let i = 0; i < 1500; i++) {
    const height = grid.rows.length
    const width = grid.aligns.length
    const area = rangeBetween(grid, { r: next(height), c: next(width) }, { r: next(height), c: next(width) })
    grid = [
      () => (height < 7 ? insertRow(grid, next(height + 1)) : removeRow(grid, next(height))),
      () => (width < 7 ? insertColumn(grid, next(width + 1)) : removeColumn(grid, next(width))),
      () => removeRow(grid, next(height)),
      () => removeColumn(grid, next(width)),
      () => moveRow(grid, next(height), 1),
      () => moveColumn(grid, next(width), 1),
      () => (area.h * area.w > 1 ? mergeRange(grid, area) : grid),
      () => (next(2) ? splitRange(grid, area) : setHeading(grid, area, next(2) === 1)),
      () => setText(grid, area.r, area.c, `w${i}`),
    ][next(9)]() || grid
    assert.ok(grid.rows.every((row) => row.length === grid.aligns.length))
    assert.ok(grid.rows[0].every((cell) => cell.heading))
    for (const m of grid.merges) {
      assert.ok(m.h * m.w > 1 && m.r + m.h <= grid.rows.length && m.c + m.w <= grid.aligns.length)
    }
    grid.rows.forEach((row, r) => row.forEach((cell, c) => {
      const inside = grid.merges.filter((m) => r >= m.r && r < m.r + m.h && c >= m.c && c < m.c + m.w)
      assert.ok(inside.length < 2)
      if (inside[0] && (inside[0].r !== r || inside[0].c !== c)) assert.equal(cell.text, '')
    }))
    if (mergesHold(grid)) assert.deepEqual(texts(readTable(writeTable(grid))), texts(grid))
  }
})
