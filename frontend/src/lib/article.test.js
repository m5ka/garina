import { test } from 'node:test'
import assert from 'node:assert/strict'
import { articleHtml } from './article.js'
import { linkAt, linkMarkdown, linkTarget, pictureId, pictureMarkdown, webUrl } from './mdlink.js'

const picture = { id: 12, url: '/api/picture-files/a.webp', thumb: '/api/picture-files/a-t.webp', width: 800, height: 600, thumb_width: 480, thumb_height: 360, title: 'Map', description: 'A **map**', translation: 'tr' }

test('table of contents', () => {
  const { html, toc } = articleHtml('# Early *history*\n\n## Bāgs & co\n\n## Bāgs & co\n\n#### Deep\n\n# App\n\n[up](#bāgs-co)')
  assert.deepEqual(toc.map((h) => [h.number, h.id, h.text, h.depth]), [
    ['1', 'h-early-history', 'Early history', 1], ['2', 'h-bags-co', 'Bāgs & co', 1], ['3', 'h-bags-co-2', 'Bāgs & co', 1],
    ['3.1', 'h-deep', 'Deep', 2], ['4', 'h-app', 'App', 1]])
  assert.match(html, /<h2 id="h-early-history">Early <em>history<\/em><\/h2>/)
  assert.match(html, /href="#h-bags-co"/)
})

test('pictures', () => {
  const { html, pictures } = articleHtml('![](picture:12) Some text.\n![A *caption*](picture:12 "left") ![gone](picture:9)', { pictures: { 12: picture } })
  assert.equal(pictures.length, 2)
  assert.match(html, /^<figure class="wiki-picture right">.*A <strong>map<\/strong><span class="translation">tr<\/span>/)
  assert.match(html, /<figure class="wiki-picture left">.*A <em>caption<\/em>/)
  assert.match(html, /<\/figure><p>\s*Some text\.<\/p>\s*$/)
  assert.doesNotMatch(html, /gone/)
  assert.match(articleHtml('![](picture:9)', { showMissing: true }).html, /Picture 9 is not in the library/)
  assert.doesNotMatch(articleHtml('![x](https://evil.example/x.png)').html, /<img/)
})

test('HTML in an article is shown as text', () => {
  const { html } = articleHtml('<div class="x" onclick="y">hi</div>\n\na<sup>2</sup> <b>b</b><br>\n\n![<img src=x onerror=y>](picture:12)', { pictures: { 12: picture } })
  assert.doesNotMatch(html, /<div|<b>|<img src=x/)
  assert.match(html, /a<sup>2<\/sup>/)
})

test('links as written', () => {
  const line = 'See [bāgs \\[x\\]](/entry/12), [W](https://en.wikipedia.org/wiki/A_(b)) and ![c](picture:3 "left").'
  assert.deepEqual(linkAt(line, 8), { from: 4, to: 27, picture: false, text: 'bāgs \\[x\\]', href: '/entry/12', title: '' })
  assert.equal(linkAt(line, 40).href, 'https://en.wikipedia.org/wiki/A_(b)')
  assert.deepEqual([linkAt(line, 80).picture, linkAt(line, 80).title, pictureId(linkAt(line, 80).href)], [true, 'left', 3])
  assert.equal(linkAt(line, 2), null)
  assert.equal(linkAt(line, 28), null)
  assert.deepEqual(linkTarget('/entry/12'), { kind: 'entry', id: 12 })
  assert.deepEqual(linkTarget('/wiki/calendar'), { kind: 'article', section: 'wiki', slug: 'calendar' })
  assert.deepEqual(linkTarget('/culture/feasts'), { kind: 'article', section: 'culture', slug: 'feasts' })
  assert.equal(linkMarkdown('a [b] \\[c\\]', '/entry/1'), '[a \\[b\\] \\[c\\]](/entry/1)')
  assert.equal(pictureMarkdown(3, 'a  b', 'wide'), '![a b](picture:3 "wide")')
  assert.equal(webUrl('en.wikipedia.org/wiki/A_(b)'), 'https://en.wikipedia.org/wiki/A_%28b%29')
  assert.equal(webUrl('javascript:alert(1)'), '')
  assert.equal(webUrl('//evil.example'), '')
})

test('a second text on a page has ids of its own', () => {
  const { html, toc } = articleHtml('## Notes\n\n[up](#notes)', { idPrefix: 'p-' })
  assert.equal(toc[0].id, 'p-notes')
  assert.match(html, /<h2 id="p-notes">.*href="#p-notes"/s)
})

test('blocks know the line they begin on', () => {
  const text = '::: infobox Box\na: b\n:::\n\nOne\ntwo\n\n\n## Heading\n![](picture:1)\nthree\n\n- a\n- b\n\n> kar esti\n>: here be-3S\n\n| a | b |\n|---|---|\n| c | d |\n\n```\ncode\n\nmore\n```\n\nlast'
  const source = text.split('\n')
  const { html } = articleHtml(text, { lines: true, showMissing: true })
  const starts = [...html.matchAll(/<(\w+) data-line="(\d+)"/g)].map(([, tag, n]) => [tag, source[n]])
  assert.deepEqual(starts.slice(-8), [
    ['p', 'One'], ['h2', '## Heading'], ['p', '![](picture:1)'], ['ul', '- a'], ['blockquote', '> kar esti'],
    ['table', '| a | b |'], ['pre', '```'], ['p', 'last'],
  ])
  assert.equal(html.replace(/ data-line="\d+"/g, ''), articleHtml(text, { showMissing: true }).html)
})
