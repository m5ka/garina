import { test } from 'node:test'
import assert from 'node:assert/strict'
import { articleHtml } from './article.js'
import { findInfoboxes, infoboxMarkdown, readInfobox } from './infobox.js'

const BOX = `:::infobox Urdia
![The *harbour*](picture:3)
![Arms](picture:4) ![](picture:5)
## Geography
Capital: [bāgs: x](/entry/12)
Languages: Oderian
  Latin
[Area](/entry/3): 12 km<sup>2</sup>
Just text at 10:30
:::`
const picture = (id) => ({ id, url: `/api/picture-files/${id}.webp`, thumb: `/api/picture-files/${id}-t.webp`, width: 800, height: 600, thumb_width: 480, thumb_height: 360, title: `P${id}`, description: `Library ${id}`, translation: '' })
const pictures = { 3: picture(3), 4: picture(4), 5: picture(5) }

test('reading and writing an infobox', () => {
  const { title, rows, raw } = readInfobox(`${BOX}\n\nText.`)
  assert.equal(raw, BOX)
  assert.equal(title, 'Urdia')
  assert.deepEqual(rows, [
    { type: 'pictures', pictures: [{ id: 3, caption: 'The *harbour*' }] },
    { type: 'pictures', pictures: [{ id: 4, caption: 'Arms' }, { id: 5, caption: '' }] },
    { type: 'heading', text: 'Geography' },
    { type: 'property', label: 'Capital', value: '[bāgs: x](/entry/12)' },
    { type: 'property', label: 'Languages', value: 'Oderian\nLatin' },
    { type: 'property', label: '[Area](/entry/3)', value: '12 km<sup>2</sup>' },
    { type: 'text', text: 'Just text at 10:30' },
  ])
  assert.equal(infoboxMarkdown({ title, rows }), BOX)
})

test('whatever is typed in the form comes back the same', () => {
  const rows = [
    { type: 'property', label: 'Note: old', value: ':::\n# a: b' },
    { type: 'property', label: '# 1', value: '' },
    { type: 'text', text: 'Not a label: no\nsecond: line' },
    { type: 'text', text: '## not a heading' },
    { type: 'text', text: ':::' },
  ]
  const text = infoboxMarkdown({ rows })
  assert.deepEqual(readInfobox(text), { raw: text, title: '', rows })
  assert.equal(infoboxMarkdown({ rows: [{ type: 'property', label: '', value: ' ' }, { type: 'heading', text: '' }, { type: 'pictures', pictures: [] }] }), '')
})

test('finding infoboxes', () => {
  const text = `Intro.\n${BOX}\nAfter.\n\n\`\`\`\n${BOX}\n\`\`\`\n\n:::infobox\n:::\n\n:::infobox never closed`
  const found = findInfoboxes(text)
  assert.deepEqual(found.map((b) => text.slice(b.from, b.to)), [BOX, ':::infobox\n:::'])
  assert.equal(readInfobox(':::infoboxes\n:::'), null)
})

test('an infobox in an article', () => {
  const { html, toc, pictures: shown } = articleHtml(`Intro.\n${BOX}\nAfter.\n\n## Real`, { pictures })
  assert.match(html, /^<p>Intro\.<\/p>\s*<aside class="infobox"><table><caption>Urdia<\/caption>/)
  assert.match(html, /<\/table><\/aside>\s*<p>After\.<\/p>/)
  assert.match(html, /<th colspan="2" scope="colgroup" class="infobox-heading">Geography<\/th>/)
  assert.match(html, /<th scope="row">Languages<\/th><td>Oderian<br>Latin<\/td>/)
  assert.match(html, /<th scope="row"><a href="\/entry\/3" class="entry-link">Area<\/a><\/th>/)
  assert.equal(html.match(/class="infobox-pictures"/g).length, 2)
  assert.match(html, /<figcaption>The <em>harbour<\/em><\/figcaption>/)
  assert.match(html, /<figcaption>Library 5<\/figcaption>/)
  assert.deepEqual(shown.map((p) => p.id), [3, 4, 5])
  assert.deepEqual(toc.map((h) => h.text), ['Real']) // its subheadings are not sections of the article
})

test('infobox: title, small pictures, missing pictures, HTML', () => {
  const box = ':::infobox\nFlag: ![x](picture:3)\n![](picture:9)\n<b>x</b>: <script>\n:::'
  const { html } = articleHtml(box, { pictures, title: 'A & <b>' })
  assert.match(html, /<caption>A &amp; &lt;b&gt;<\/caption>/)
  assert.match(html, /<td><a [^>]*class="infobox-icon"[^>]*><img [^>]*><\/a><\/td>/)
  assert.doesNotMatch(html, /infobox-pictures|<b>|<script/)
  assert.match(articleHtml(box, { showMissing: true }).html, /Picture 9 is not in the library/)
  assert.doesNotMatch(articleHtml(':::infobox\nA: b').html, /<aside/)
})
