import { test } from 'node:test'
import assert from 'node:assert/strict'
import { articleHtml } from './article.js'

const html = (text, options) => articleHtml(text, options).html
/** The columns of the gloss, each its cells' words without tags. */
const columns = (h) => h.split('<span class="interlinear-word">').slice(1).map((c) =>
  c.split('</div>')[0].split(/<span class="interlinear-(?:text|gloss)">/).slice(1).map((s) => s.replace(/<[^>]*>/g, '').trim()))

test('a gloss stands under the words of the line above it', () => {
  const h = html('> welas esti gmān en mejami\n>: good-NOM.SG.M be-3SG.IND.PRS man-NOM.SG in market-DAT.SG')
  assert.deepEqual(columns(h), [['welas', 'good-NOM.SG.M'], ['esti', 'be-3SG.IND.PRS'], ['gmān', 'man-NOM.SG'], ['en', 'in'], ['mejami', 'market-DAT.SG']])
  assert.match(h, /good-<span class="grammar">NOM<\/span>\.<span class="grammar">SG<\/span>\.<span class="grammar">M<\/span>/)
  assert.match(h, /be-<span class="grammar">3SG<\/span>/)
})

test('only the line directly above is glossed; the rest stays text', () => {
  const h = html('Before\n> Intro *here*\n> a b\n>: x y\n> ‘tr’\n>\n> c\n>: z\n\nAfter')
  assert.match(h, /^<p>Before<\/p>\s*<blockquote>\s*<p>Intro <em>here<\/em><\/p>\s*<div class="interlinear">/)
  assert.match(h, /<\/div>\s*<p>‘tr’<\/p>\s*<div class="interlinear">.*<\/div>\s*<\/blockquote>\s*<p>After<\/p>\s*$/s)
  assert.deepEqual(columns(h), [['a', 'x'], ['b', 'y'], ['c', 'z']])
})

test('glosses alone, several, and of other lengths', () => {
  assert.deepEqual(columns(html('>: good-NOM')), [['good-NOM']])
  assert.deepEqual(columns(html('> # Title\n>: a')), [['a']])
  assert.deepEqual(columns(html('> ab c\n>: a-b c\n>: X-Y Z')), [['ab', 'a-b', 'X-Y'], ['c', 'c', 'Z']])
  assert.deepEqual(columns(html('> a b\n>: x')), [['a', 'x'], ['b', '']])
  assert.deepEqual(columns(html('> a\n>: x y')), [['a', 'x'], ['', 'y']])
  assert.deepEqual(columns(html('> a\u00a0b c\n>: x y')), [['a\u00a0b', 'x'], ['c', 'y']])
})

test('marks and links over several words', () => {
  const h = html('> **a b** [c d](/entry/1)\n>: w x y z', { entryText: (t) => t.toUpperCase() })
  assert.match(h, /<strong>a<\/strong>.*<strong>b<\/strong>.*<a href="\/entry\/1" class="entry-link">C<\/a>.*>D<\/a>/)
  assert.equal(columns(h).length, 4)
})

test('capitals that are words, and HTML', () => {
  assert.doesNotMatch(html('>: I see Maria'), /grammar/)
  assert.doesNotMatch(html('> <b>a</b>\n>: <img src=x>'), /<b>|<img/)
})

test('other quotations stay as they were', () => {
  assert.equal(html('> a\n> b'), '<blockquote>\n<p>a<br>b</p>\n</blockquote>\n')
  assert.match(html('- x\n\n  > a\n  >: b'), /<li>.*<blockquote>\s*<div class="interlinear">/s)
  assert.match(html('> > a\n> >: b'), /<blockquote>\s*<blockquote>\s*<div class="interlinear">/)
})
