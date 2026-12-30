// Recordings of words and sentences: from the microphone to what the server takes, a WAV file of
// one fixed shape (backend/dictionary/recordings.py), which it makes an MP3 of. Every browser
// records another format; decoding it here means the server never has to.

export const RATE = 24_000 // keep in step with recordings.py
export const MAX_SECONDS = 30

const WINDOW = RATE / 100 // 10 ms
const BEFORE = 0.15 * RATE // left in front of the first sound: soft consonants begin below the threshold
const AFTER = 0.25 * RATE

/** The part with speech in it; empty if nothing was heard. */
export function trimSilence(samples) {
  const levels = []
  for (let i = 0; i < samples.length; i += WINDOW) {
    const part = samples.subarray(i, i + WINDOW)
    levels.push(Math.sqrt(part.reduce((sum, s) => sum + s * s, 0) / part.length))
  }
  const sorted = levels.toSorted((a, b) => a - b)
  const loudest = sorted.at(-1) ?? 0
  if (loudest < 0.001) return samples.subarray(0, 0)
  const noise = sorted[Math.floor(sorted.length / 10)] // the room, in the quietest tenth
  const threshold = Math.min(Math.max(loudest * 0.02, noise * 2.5), loudest * 0.2)
  const heard = (level) => level >= threshold
  const start = levels.findIndex(heard) * WINDOW - BEFORE
  const end = (levels.findLastIndex(heard) + 1) * WINDOW + AFTER
  return samples.subarray(Math.max(0, start), Math.min(samples.length, end))
}

/** Equally loud, whatever the microphone (up to a point: silence is not to become noise). */
export function normalise(samples) {
  const peak = samples.reduce((max, s) => Math.max(max, Math.abs(s)), 0)
  const gain = peak ? Math.min(0.89 / peak, 12) : 1
  return samples.map((s) => s * gain)
}

/** 16-bit mono samples behind a 44-byte header. */
export function encodeWav(samples) {
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2))
  const text = (at, s) => [...s].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)))
  text(0, 'RIFF')
  view.setUint32(4, 36 + samples.length * 2, true)
  text(8, 'WAVEfmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true) // plain samples
  view.setUint16(22, 1, true) // mono
  view.setUint32(24, RATE, true)
  view.setUint32(28, RATE * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  text(36, 'data')
  view.setUint32(40, samples.length * 2, true)
  samples.forEach((s, i) => view.setInt16(44 + i * 2, Math.round(Math.max(-1, Math.min(1, s)) * 32767), true))
  return view.buffer
}

/** What the browser recorded, as samples at RATE. */
async function decode(blob) {
  // decoding for a context converts to its rate
  const audio = await new OfflineAudioContext(1, 1, RATE).decodeAudioData(await blob.arrayBuffer())
  const mono = new Float32Array(audio.length)
  for (let c = 0; c < audio.numberOfChannels; c++) {
    audio.getChannelData(c).forEach((s, i) => { mono[i] += s / audio.numberOfChannels })
  }
  return mono
}

/** A recording ready to send: only the speech, at an even loudness. */
export async function prepare(blob) {
  const speech = trimSilence(await decode(blob))
  if (!speech.length) throw new Error('Nothing was heard. Check that the right microphone is on.')
  return new Blob([encodeWav(normalise(speech.subarray(0, MAX_SECONDS * RATE)))], { type: 'audio/wav' })
}

/** 3400 ms → “0:03” */
export const clock = (ms) => `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, '0')}`

/** Whether what was said is no longer what is written (highlighting and spaces aside). */
export function outdated(recording, text) {
  const plain = (s) => (s || '').replace(/[\s*]+/g, ' ').trim()
  return !!recording && plain(recording.said) !== plain(text)
}
