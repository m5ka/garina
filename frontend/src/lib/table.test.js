import { test } from 'node:test'
import assert from 'node:assert/strict'
import { articleHtml } from './article.js'
import { NEW_TABLE } from './table.js'

const html = (...lines) => articleHtml(lines.join('\n')).html.replace(/\n/g, '')

test('an ordinary table stays one', () => {
  assert.equal(html('| a | b |', '|---|--:|', '| 1 | 2 |', '| *x* | |'),
    '<table><thead><tr><th scope="col">a</th><th align="right" scope="col">b</th></tr></thead>'
    + '<tbody><tr><td>1</td><td align="right">2</td></tr><tr><td><em>x</em></td><td align="right"></td></tr></tbody></table>')
})

test('cells merge to the left and upwards', () => {
  assert.equal(html('| a | < | c |', '|---|---|---|', '| 1 | 2 | 3 |', '| ^ | 4 | < |', '| ^ | ^ | ^ |'),
    '<table><thead><tr><th colspan="2" scope="colgroup">a</th><th scope="col">c</th></tr></thead>'
    + '<tbody><tr><td rowspan="3">1</td><td>2</td><td>3</td></tr><tr><td colspan="2" rowspan="2">4</td></tr><tr></tr></tbody></table>')
  // a block of two by two, with either sign in its corner
  for (const corner of ['<', '^']) {
    assert.match(html('| a | b | c |', '|---|---|---|', '| 1 | < | 3 |', `| ^ | ${corner} | 4 |`),
      /<tr><td colspan="2" rowspan="2">1<\/td><td>3<\/td><\/tr><tr><td>4<\/td><\/tr>/)
  }
})

test('signs with nothing to join are shown', () => {
  assert.match(html('| < | b |', '|---|---|', '| ^ | 2 |'), /<th scope="col">&lt;<\/th>.*<td>\^<\/td>/)
  // the cell above is wider: it cannot grow by half
  assert.match(html('| a | b |', '|---|---|', '| 1 | < |', '| ^ | 2 |'), /<td colspan="2">1<\/td><\/tr><tr><td>\^<\/td><td>2<\/td>/)
  assert.match(html('| a | b |', '|---|---|', '| 1 | \\< |', '| 2 | \\^ |'), /<td>&lt;<\/td>.*<td>\^<\/td>/)
})

test('headings: of rows, of several rows of columns, across the table', () => {
  const out = html('| Case | Singular | < |', '|---|---|---|', '| ^ | **m.** | **f.** |', '| **strong** | < | < |', '| **nom.** | -as | **-ā** x |')
  assert.equal(out, '<table><thead><tr><th rowspan="2" scope="col">Case</th><th colspan="2" scope="colgroup">Singular</th></tr>'
    + '<tr><th scope="col">m.</th><th scope="col">f.</th></tr></thead>'
    + '<tbody><tr><th colspan="3" scope="colgroup">strong</th></tr>'
    + '<tr><th scope="row">nom.</th><td>-as</td><td><strong>-ā</strong> x</td></tr></tbody></table>')
})

test('an empty first row is left out', () => {
  assert.equal(html('| | |', '|---|---|', '| **a** | 1 |'), '<table><tbody><tr><th scope="row">a</th><td>1</td></tr></tbody></table>')
})

test('links and scripts in cells; no HTML', () => {
  const out = html('| a |', '|---|', '| [bāgs](/entry/1) h~2~ <b>x</b> |')
  assert.match(out, /<a href="\/entry\/1" class="entry-link">bāgs<\/a> h<sub>2<\/sub> &lt;b&gt;x&lt;\/b&gt;/)
})

test('the table the editor begins with', () => {
  assert.match(html(...NEW_TABLE.split('\n')), /<th colspan="2" scope="colgroup">Singular<\/th>.*<\/tr><tr><th scope="col">Case<\/th>.*<tbody><tr><th scope="row">nom\.<\/th>/)
})

test('every place of the grid is filled once', () => {
  // random tables: rows × columns = the sum of the cells' areas
  let seed = 7
  const next = (n) => (seed = (seed * 1103515245 + 12345) % 2147483648) % n
  for (let i = 0; i < 400; i++) {
    const width = 1 + next(5)
    const height = 1 + next(6)
    const row = () => `| ${Array.from({ length: width }, () => ['x', '**b**', '<', '^', '<', '^', ''][next(7)]).join(' | ')} |`
    const lines = [`| ${Array.from({ length: width }, () => ['h', '<', 'h'][next(3)]).join(' | ')} |`, `|${'---|'.repeat(width)}`, ...Array.from({ length: height }, row)]
    const out = html(...lines)
    let area = 0
    for (const [, attrs] of out.matchAll(/<t[hd]\b([^>]*)>/g)) area += Number(/colspan="(\d+)"/.exec(attrs)?.[1] || 1) * Number(/rowspan="(\d+)"/.exec(attrs)?.[1] || 1)
    assert.equal(area, width * (height + 1), lines.join('\n'))
  }
})
