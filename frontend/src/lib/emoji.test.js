import { test } from 'node:test'
import assert from 'node:assert/strict'
import groupsData from 'unicode-emoji-json/data-by-group.json' with { type: 'json' }
import keywords from 'emojilib' with { type: 'json' }
import { emojiIn, emojiIndex, searchEmoji, suggestEmoji, toned, toneOf } from './emoji.js'

const groups = emojiIndex(groupsData, keywords)
const find = (q, n = 5) => searchEmoji(groups, q).slice(0, n).map((e) => e.emoji)

test('emoji are found by name, keyword, beginnings and several words', () => {
  assert.ok(find('sun').includes('☀️'))
  assert.equal(find('fire')[0], '🔥')
  assert.equal(find('Red  heart')[0], '❤️')
  assert.ok(find('eleph').includes('🐘'))
  assert.deepEqual(find('qqqq'), [])
  assert.deepEqual(find('  '), [])
})

test('a meaning suggests emoji', () => {
  const some = (text) => suggestEmoji(groups, text).map((e) => e.emoji)
  assert.ok(some('the sun, daylight').includes('☀️'))
  assert.ok(some('(female) horse').includes('🐎'))
  assert.ok(some('horse').length <= 8)
  assert.deepEqual(some('the of'), [])
})

test('skin tones', () => {
  assert.equal(toned('👋', '🏽'), '👋🏽')
  assert.equal(toned('🕵️‍♂️', '🏻'), '🕵🏻‍♂️')
  assert.equal(toned('🧑‍🤝‍🧑', '🏿'), '🧑🏿‍🤝‍🧑🏿')
  assert.equal(toned('🤝', '🏿'), '🤝🏿')
  assert.equal(toned('👋', ''), '👋')
  assert.equal(toneOf('🧔🏻‍♂️'), '🏻')
  assert.equal(toneOf('🌿'), '')
})

test('an emoji typed or pasted', () => {
  assert.equal(emojiIn(' 👨‍❤️‍🧑 x'), '👨‍❤️‍🧑')
  assert.equal(emojiIn('🇩🇪'), '🇩🇪')
  assert.equal(emojiIn('1️⃣'), '1️⃣')
  assert.equal(emojiIn('sun 12 #'), '')
})
