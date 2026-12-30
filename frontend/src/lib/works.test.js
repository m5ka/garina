import { test } from 'node:test'
import assert from 'node:assert/strict'
import { byline } from './works.js'

const text = (w) => byline(w).map((part) => part.title ?? part).join('')
const dickens = { slug: 'charles-dickens', title: 'Charles Dickens' }
const k = { slug: 'keunfritus', title: 'Keunfritus' }

test('bylines name the author and translator, as parts to link', () => {
  const carol = { kind: 'translation', original_title: 'A Christmas Carol', author: dickens, translator: k }
  assert.equal(text(carol), 'A Christmas Carol by Charles Dickens, translated by Keunfritus')
  assert.deepEqual(byline(carol).filter((p) => p.slug), [dickens, k])
  assert.equal(text({ kind: 'translation', original_title: '', author: dickens, translator: null }), 'by Charles Dickens')
  assert.equal(text({ kind: 'translation', original_title: 'X', author: null, translator: null }), 'X')
  assert.equal(text({ kind: 'translation', original_title: '', author: null, translator: k }), 'translated by Keunfritus')
  assert.equal(text({ kind: 'original', original_title: '', author: k, translator: null }), 'by Keunfritus')
  assert.deepEqual(byline({ kind: 'original', author: null }), [])
})
