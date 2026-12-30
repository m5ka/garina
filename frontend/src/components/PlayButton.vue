<script setup>
// Listen to a recording of a word or sentence; pressed again, it stops.
import { computed, onBeforeUnmount } from 'vue'
import { play, playing, stopPlaying } from '../lib/player.js'
import { toast } from '../lib/store.js'
import AppIcon from './AppIcon.vue'

const props = defineProps({
  recording: { type: Object, required: true },
  name: { type: String, required: true }, // what is said: “abāl”, “this sentence”
  size: { type: Number, default: 18 },
})
const on = computed(() => playing.value === props.recording.url)

async function toggle() {
  if (on.value) return stopPlaying()
  try {
    await play(props.recording.url)
  } catch {
    toast('The recording could not be played', { kind: 'error' })
  }
}
onBeforeUnmount(() => { if (on.value) stopPlaying() })
</script>

<template>
  <button type="button" class="btn btn-sm btn-icon play" :class="{ on }" :title="on ? 'Stop' : 'Listen'" :aria-label="on ? 'Stop' : `Listen to ${name}`" @click="toggle">
    <AppIcon :name="on ? 'Stop' : 'Listen'" :size="size" />
  </button>
</template>

<style scoped>
.play {
  flex: none;
  --btn-text: var(--color-link);
  &.on { background: var(--color-fill); }
}
</style>
