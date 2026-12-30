// The microphone, for the recordings in the word editor. One recording at a time.
import { ref } from 'vue'
import { MAX_SECONDS, prepare } from './audio.js'
import { upload } from './api.js'

/** Whether something is being recorded or sent: a save must wait for it. */
export const busy = ref(false)

const REFUSED = {
  NotAllowedError: 'The browser does not let this site use the microphone. Allow it in the site’s settings, beside the address.',
  NotFoundError: 'No microphone was found.',
  NotReadableError: 'The microphone could not be used. Perhaps another program is using it.',
}

/** Start recording. `done` gives the recording once stopped (by hand, after MAX_SECONDS, or because
 * the microphone was unplugged), or null if cancelled. */
export async function record() {
  if (!navigator.mediaDevices || !window.MediaRecorder) throw new Error('This browser can’t record here (it needs a secure connection, https).')
  let stream
  try {
    // as it is: what is meant for calls swallows the beginnings of words
    stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } })
  } catch (e) {
    throw new Error(REFUSED[e.name] || 'The microphone could not be used.')
  }
  const release = () => stream.getTracks().forEach((t) => t.stop())
  try {
    const recorder = new MediaRecorder(stream)
    const chunks = []
    let cancelled = false
    recorder.ondataavailable = (e) => chunks.push(e.data)
    const done = new Promise((resolve) => {
      recorder.onstop = () => {
        clearTimeout(limit)
        release()
        resolve(cancelled ? null : new Blob(chunks, { type: recorder.mimeType }))
      }
    })
    const stop = () => { if (recorder.state !== 'inactive') recorder.stop() }
    recorder.start()
    const limit = setTimeout(stop, MAX_SECONDS * 1000)
    return { done, stop, cancel: () => { cancelled = true; stop() } }
  } catch {
    release()
    throw new Error('This browser could not record.')
  }
}

/** → { id, url, duration }; it belongs to the word or sentence once the entry is saved. */
export async function uploadRecording(blob) {
  const data = new FormData()
  data.append('file', await prepare(blob), 'recording.wav')
  return upload('/recordings', data)
}
