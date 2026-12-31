import test from 'node:test'
import assert from 'node:assert/strict'
import { asUrl, wikiPage } from './seeAlso.js'

test('addresses, with or without https://', () => {
  assert.equal(asUrl(' https://a.org/x '), 'https://a.org/x')
  assert.equal(asUrl('a.org/x'), 'https://a.org/x')
  assert.equal(asUrl('Zeus'), '')
})

test('a page on Wikipedia or Wiktionary by its title', () => {
  assert.deepEqual(wikiPage('wikipedia', ' Zeus  Ammon '), { url: 'https://en.wikipedia.org/wiki/Zeus_Ammon', label: 'Zeus Ammon' })
  assert.deepEqual(wikiPage('wiktionary', 'fenestra#Latin'), { url: 'https://en.wiktionary.org/wiki/fenestra#Latin', label: 'fenestra' })
  assert.equal(wikiPage('wikipedia', 'Who? (50% off)').url, 'https://en.wikipedia.org/wiki/Who%3F_(50%25_off)')
  assert.equal(wikiPage('wiktionary', 'θεός').url, 'https://en.wiktionary.org/wiki/%CE%B8%CE%B5%CF%8C%CF%82')
  assert.equal(wikiPage('wikipedia', 'Node.js').url, 'https://en.wikipedia.org/wiki/Node.js') // no address
  assert.equal(wikiPage('wikipedia', '  '), null)
})

test('a pasted address stays as it is, in any language', () => {
  assert.deepEqual(wikiPage('wikipedia', 'https://de.wikipedia.org/wiki/Zeus_(Mythologie)#Kult'),
    { url: 'https://de.wikipedia.org/wiki/Zeus_(Mythologie)#Kult', label: 'Zeus (Mythologie)' })
  assert.equal(wikiPage('wiktionary', 'en.wiktionary.org/wiki/%CE%B8').label, 'θ')
  assert.equal(wikiPage('wikipedia', 'https://en.wikipedia.org/wiki/50%').label, '50%')
})
