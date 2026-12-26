import { test } from 'node:test'
import assert from 'node:assert/strict'
import { classical, respell, respellForms, respellWords } from './oderian.js'
import { articleHtml } from './article.js'

const medieval = { orthography: 'medieval', reflex: 'f' }
const p = { orthography: 'classical', reflex: 'p' }

test('the classical spelling is as stored', () => {
  assert.equal(respell('Wadgarinas urdabāgs, fjū'), 'Wadgarinas urdabāgs, fjū')
  assert.equal(respell(null), '')
})

test('medieval: acutes for macrons, u and i for w and j', () => {
  assert.equal(respell('Wadgarinas urdabāgs', medieval), 'Uadgarinas urdabágs')
  assert.equal(respell('Jāwēī wūfō', medieval), 'Iáuéí uúfó')
  assert.equal(respell('-V̄jas', medieval), '-V́ias')
})

test('p for f, alone and with the medieval spelling', () => {
  assert.equal(respell('Fātar feluksān', p), 'Pātar peluksān')
  assert.equal(respell('fātar', { ...medieval, reflex: 'p' }), 'pátar')
})

test('typed words get macrons for acutes, and keep their p', () => {
  assert.equal(classical('Pátar -{p,d}ám'), 'Pātar -{p,d}ām')
  assert.equal(classical('ćhaj'), 'ćhaj')
  assert.equal(classical(respell('fātar', medieval)), 'fātar')
})

test('irregular forms keep their grammar terms', () => {
  assert.equal(respellForms('pf. fefar·, feminine fātrā', p), 'pf. pepar·, feminine pātrā')
})

test('links to entries: only the entry’s own words', () => {
  assert.equal(respellWords('Fātar, the father', ['fātar'], p), 'Pātar, the father')
  const words = { 12: ['fātar'] }
  const entryText = (text, id) => respellWords(text, words[id], p)
  const { html, toc } = articleHtml('## [fātar](/entry/12)\n\n[**fātar** of](/entry/12) [fātar](/entry/3) fātar', { entryText })
  assert.match(html, /<strong>pātar<\/strong> of<\/a> <a href="\/entry\/3" class="entry-link">fātar<\/a> fātar/)
  assert.equal(toc[0].id, 'h-fatar') // addresses don't change with the spelling
  assert.equal(toc[0].text, 'pātar')
})
