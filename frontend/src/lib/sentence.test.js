import { test } from 'node:test'
import assert from 'node:assert/strict'
import { sentenceHtml, sentenceText, toggleMark } from './sentence.js'

test('bold and italics', () => {
  assert.equal(sentenceHtml('raudas **abāl** *esti*'), 'raudas <strong>abāl</strong> <em>esti</em>')
  assert.equal(sentenceHtml('**abāl**am ***x***'), '<strong>abāl</strong>am <em><strong>x</strong></em>')
  assert.equal(sentenceHtml(''), '')
})

test('anything else stays as typed', () => {
  for (const text of ['*abūl → *afal', '[ab](c) [...] ~~d~~ `e` H~2~O', 'https://a.example www.a.example', '# a', 'one  \ntwo\nthree', '1 * 2 * 3', '___ a ___']) {
    assert.equal(sentenceHtml(text), text)
  }
  assert.equal(sentenceHtml('<a>bc <img src=x onerror=y>'), '&lt;a&gt;bc &lt;img src=x onerror=y&gt;')
  assert.equal(sentenceHtml('<b>**a**</b>'), '&lt;b&gt;<strong>a</strong>&lt;/b&gt;')
  assert.equal(sentenceHtml('\\*a\\*'), '*a*')
})

test('without the marks', () => {
  assert.equal(sentenceText('[+PST.PTC] *forms the **past** tense*'), '[+PST.PTC] forms the past tense')
  assert.equal(sentenceText('*éowine <b> & \\*a\\*'), '*éowine <b> & *a*')
  assert.equal(sentenceText(undefined), '')
})

test('marking words', () => {
  // | and | around what is selected
  const press = (shown, mark) => {
    const [a, b, c = null] = shown.split('|')
    const text = a + b + (c ?? '')
    const t = toggleMark(text, a.length, c === null ? a.length : a.length + b.length, mark)
    const out = text.slice(0, t.from) + t.insert + text.slice(t.to)
    return `${out.slice(0, t.start)}|${out.slice(t.start, t.end)}|${out.slice(t.end)}`
  }
  assert.equal(press('raudas |abāl| esti', '**'), 'raudas **|abāl|** esti')
  assert.equal(press('raudas **|abāl|** esti', '**'), 'raudas |abāl| esti')
  assert.equal(press('raudas ab|āl esti', '**'), 'raudas **|abāl|** esti')
  assert.equal(press('raudas |abāl |esti', '*'), 'raudas *|abāl|* esti')
  assert.equal(press('|**abāl**|', '**'), '|abāl|')
  assert.equal(press('**|abāl|**', '*'), '***|abāl|***')
  assert.equal(press('***|abāl|***', '**'), '*|abāl|*')
  assert.equal(press('***|abāl|***', '*'), '**|abāl|**')
  assert.equal(press('a | b', '**'), 'a **||** b')
})
