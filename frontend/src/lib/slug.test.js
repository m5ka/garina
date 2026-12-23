import { test } from 'node:test'
import assert from 'node:assert/strict'
import { slugify } from './slug.js'

// Keep in step with backend/wiki/tests.py (TextTests.test_slugs).
test('slugs', () => {
  assert.equal(slugify('Wadgarinas Urdabāgs'), 'wadgarinas-urdabags')
  assert.equal(slugify('  The king’s  “road” (north) '), 'the-kings-road-north')
  assert.equal(slugify('Mediæval Þing — 1200'), 'mediaeval-thing-1200')
  assert.equal(slugify('āēīōū Ǖ'), 'aeiou-u')
  assert.equal(slugify('𐌀𐌁'), '')
})
