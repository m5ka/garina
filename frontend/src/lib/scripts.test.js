import { test } from 'node:test'
import assert from 'node:assert/strict'
import { articleHtml } from './article.js'
import { withoutMarks } from './scripts.js'

const p = (text) => articleHtml(text).html.trim().replace(/^<p>|<\/p>$/g, '')

test('subscript and superscript', () => {
  assert.equal(p('C~17~H~18~F~3~NO'), 'C<sub>17</sub>H<sub>18</sub>F<sub>3</sub>NO')
  assert.equal(p('SO~4~^2-^ and ^14^C'), 'SO<sub>4</sub><sup>2-</sup> and <sup>14</sup>C')
  assert.equal(p('x^*n*~1~^ **H~2~O** [H~2~O](/wiki/water)'),
    'x<sup><em>n</em><sub>1</sub></sup> <strong>H<sub>2</sub>O</strong> <a href="/wiki/water">H<sub>2</sub>O</a>')
  assert.equal(p('~~old H~2~O~~'), '<del>old H<sub>2</sub>O</del>')
  assert.equal(p('a^<b>^'), 'a<sup>&lt;b&gt;</sup>')
})

test('signs that are no marks', () => {
  for (const text of ['x^2 + y^2', '~5 or ~6', 'a ~ b ~ c', 'a^^b^^']) assert.equal(p(text), text)
  assert.equal(p('a\\~2\\~ b\\^2\\^'), 'a~2~ b^2^')
  assert.equal(p('`H~2~O`'), '<code>H~2~O</code>')
  assert.match(p('https://a.example/~b/~c'), /href="https:\/\/a\.example\/~b\/~c"/)
})

test('in headings, infoboxes and captions', () => {
  const { html, toc } = articleHtml('## H~2~O\n\n:::infobox CO~2~\nQrtlam: C~17~H~18~F~3~NO\n:::')
  assert.deepEqual([toc[0].text, toc[0].id], ['H2O', 'h-h2o'])
  assert.match(html, /<caption>CO<sub>2<\/sub><\/caption>/)
  assert.match(html, /<td>C<sub>17<\/sub>H<sub>18<\/sub>F<sub>3<\/sub>NO<\/td>/)
  const picture = { id: 1, url: 'a', thumb: 'b', title: '', description: 'H~2~O' }
  const shown = articleHtml('![](picture:1)', { pictures: { 1: picture } }).html
  assert.match(shown, /alt="H2O"/)
  assert.match(shown, /<figcaption>H<sub>2<\/sub>O/)
  assert.equal(withoutMarks('*H*~2~O^+^, ~5'), 'H2O+, ~5')
})
