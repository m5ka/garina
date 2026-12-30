<script setup>
// In the word editor: record a word or sentence with the microphone, listen to it, record it again.
// A take is sent when it is finished, and belongs to the word or sentence when the entry is saved.
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'
import { MAX_SECONDS, clock, outdated } from '../lib/audio.js'
import { stopPlaying } from '../lib/player.js'
import { busy, record, uploadRecording } from '../lib/recorder.js'
import { store, toast } from '../lib/store.js'
import AppIcon from './AppIcon.vue'
import PlayButton from './PlayButton.vue'

const props = defineProps({
  text: { type: String, required: true }, // what is to be said
  name: { type: String, required: true }, // “the word”, “example 2”
})
const recording = defineModel({ type: Object, default: null }) // { id, url, duration, said }

const state = ref('') // asking (for the microphone), recording, sending
const elapsed = ref(0)
const field = ref(null)
const stale = computed(() => outdated(recording.value, props.text))
let session = null
let gone = false

const focus = (selector) => nextTick(() => field.value?.querySelector(selector)?.focus())

async function start() {
  if (busy.value) return
  busy.value = true
  state.value = 'asking'
  stopPlaying()
  let timer
  try {
    session = await record()
    if (gone) return session.cancel()
    state.value = 'recording'
    focus('.stop')
    const since = performance.now()
    elapsed.value = 0
    timer = setInterval(() => { elapsed.value = performance.now() - since }, 200)
    const blob = await session.done
    if (!blob) return
    state.value = 'sending'
    const sent = await uploadRecording(blob)
    if (gone) return
    recording.value = { ...sent, said: props.text }
    focus('.play')
  } catch (e) {
    if (gone) return
    toast('Not recorded', { kind: 'error', subtitle: e.message })
    if (e.status === 401) store.signInOpen = true
  } finally {
    clearInterval(timer)
    session = null
    state.value = ''
    busy.value = false
  }
}
function remove() {
  recording.value = null
  focus('.record')
}
onBeforeUnmount(() => {
  gone = true
  session?.cancel()
})
</script>

<template>
  <div ref="field" class="recording" role="group" :aria-label="`Recording of ${name}`">
    <template v-if="state === 'recording'">
      <button type="button" class="btn btn-danger btn-sm stop" @click="session?.stop()"><AppIcon name="Stop" />Stop</button>
      <span class="time mono"><span class="light" aria-hidden="true"></span>{{ clock(elapsed) }} / {{ clock(MAX_SECONDS * 1000) }}</span>
    </template>
    <span v-else-if="state" class="hint" role="status">{{ state === 'asking' ? 'Waiting for the microphone…' : 'Sending the recording…' }}</span>
    <template v-else>
      <template v-if="recording">
        <PlayButton :recording="recording" :name="name" />
        <span class="time mono">{{ (recording.duration / 1000).toFixed(1) }} s</span>
      </template>
      <button type="button" class="add-chip record" :disabled="busy || !text.trim()" :title="text.trim() ? `At most ${MAX_SECONDS} seconds. Everyone can listen to it and download it.` : 'Write it first'" @click="start"><AppIcon name="Microphone" :size="14" />{{ recording ? 'Record again' : 'Record' }}</button>
      <button v-if="recording" type="button" class="add-chip" @click="remove">Remove recording</button>
      <span v-if="stale" class="hint stale" role="status">The text has changed since this was recorded.</span>
    </template>
  </div>
</template>

<style scoped>
.recording {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.375rem;
  min-height: var(--spacing-control-sm); /* the same in every state */
}
.record {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
}
.time,
.hint {
  color: var(--color-ink-soft);
  font-size: 0.75rem;
}
.stale {
  color: var(--color-ink);
}
.light {
  display: inline-block;
  width: 0.5rem;
  height: 0.5rem;
  margin: 0 0.375rem;
  border-radius: 50%;
  background: var(--color-danger);
  animation: blink 1s ease-in-out infinite alternate;
}
@keyframes blink {
  to { opacity: 0.25; }
}
</style>
