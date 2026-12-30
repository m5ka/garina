import test from 'node:test'
import assert from 'node:assert/strict'
import { MAX_SECONDS, RATE, clock, encodeWav, normalise, outdated, trimSilence } from './audio.js'

// seconds of a tone at a loudness
const tone = (seconds, level) => Array.from({ length: seconds * RATE }, (_, i) => level * Math.sin(i / 10))
const samples = (...parts) => Float32Array.from(parts.flat())

test('silence and room noise around the speech are cut, pauses in it are not', () => {
  for (const noise of [0, 0.004]) {
    const cut = trimSilence(samples(tone(1, noise), tone(0.5, 0.3), tone(1, noise), tone(0.5, 0.3), tone(2, noise)))
    assert.ok(Math.abs(cut.length / RATE - 2.4) < 0.03, `${cut.length / RATE} s`)
  }
})

test('speech up to the ends stays whole, silence is nothing', () => {
  assert.equal(trimSilence(samples(tone(1, 0.3))).length, RATE)
  assert.equal(trimSilence(samples(tone(1, 0))).length, 0)
  assert.equal(trimSilence(samples()).length, 0)
})

test('a quiet recording is made louder, within reason', () => {
  const peak = (s) => Math.max(...normalise(Float32Array.from(s)))
  assert.ok(Math.abs(peak([0.1, -0.2]) - 0.445) < 0.001)
  assert.ok(Math.abs(peak([0.01]) - 0.12) < 0.001)
  assert.equal(peak([0]), 0)
})

test('the WAV file has the shape the server takes', () => {
  const view = new DataView(encodeWav(Float32Array.from([0, 1, -1, 2])))
  const text = (at) => String.fromCharCode(...[0, 1, 2, 3].map((i) => view.getUint8(at + i)))
  assert.deepEqual([0, 8, 12, 36].map(text), ['RIFF', 'WAVE', 'fmt ', 'data'])
  assert.deepEqual([view.byteLength, view.getUint32(4, true), view.getUint32(40, true), view.getUint32(24, true)], [52, 44, 8, RATE])
  assert.deepEqual([44, 46, 48, 50].map((at) => view.getInt16(at, true)), [0, 32767, -32767, 32767])
})

test('a recording is outdated once other words are written', () => {
  const recording = { said: 'raudas abāl' }
  assert.equal(outdated(recording, ' raudas  **abāl**'), false)
  assert.equal(outdated(recording, 'raudas bāgs'), true)
  assert.equal(outdated(null, 'raudas'), false)
})

test('durations', () => {
  assert.equal(clock(3400), '0:03')
  assert.equal(clock(MAX_SECONDS * 1000), '0:30')
})
