// Playing recordings, one at a time. They are fetched only when someone listens.
import { ref } from 'vue'

/** The address of the recording being played, or ''. */
export const playing = ref('')
let audio = null

export function stopPlaying() {
  audio?.pause()
  audio = null
  playing.value = ''
}

export async function play(url) {
  stopPlaying()
  const own = new Audio(url)
  audio = own
  playing.value = url
  const over = () => { if (audio === own) stopPlaying() }
  own.addEventListener('ended', over)
  try {
    await own.play()
    own.addEventListener('error', over)
  } catch (e) {
    if (audio !== own) return // stopped, or another one started, before it began
    stopPlaying()
    throw e
  }
}
