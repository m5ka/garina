<script setup>
// In place of what could not be loaded. When the site itself is in trouble (no connection, an error of the
// server) it says so at length, and `retry` comes by itself once the backend answers again
// (lib/connection.js). Any other error, such as an address that does not exist, is only its message.
import { computed, useId, watch } from 'vue'
import { isTrouble } from '../lib/api.js'
import { connection } from '../lib/connection.js'
import { oderian } from '../lib/settings.js'

const props = defineProps({ error: { type: Error, required: true } })
const emit = defineEmits(['retry'])

const clip = useId()
const WAVE = 'M8 95q11.5-8 23 0t23 0t23 0t23 0t23 0t23 0t23 0t23 0'
const trouble = computed(() => isTrouble(props.error))
watch(() => connection.lost, (lost) => { if (!lost && trouble.value) emit('retry') })
</script>

<template>
  <div v-if="trouble" class="load-error" role="alert">
    <!-- a trader's boat that will not get to Wadgaris today -->
    <svg viewBox="0 0 200 124" aria-hidden="true">
      <!-- what floats is seen down to the wave, along its curve -->
      <clipPath :id="clip"><path :d="`${WAVE}V0H8Z`" /></clipPath>
      <g :clip-path="`url(#${clip})`">
        <g class="boat">
          <path class="line" d="M100 74V14" />
          <path class="sail" d="M68 22H132Q140 40 130 58H70Q78 40 68 22Z" />
          <path class="stripe" d="M84 22Q93 40 86 58M116 22Q124 40 115 58" />
          <path class="line" d="M64 22H136" />
          <path class="hull" d="M38 62Q46 74 60 74H140Q154 74 162 62Q162 104 126 104H74Q38 104 38 62Z" />
          <!-- the eye that such boats had at the bow, worried -->
          <circle class="eye" cx="141" cy="86" r="6" />
          <circle class="pupil" cx="142" cy="88" r="2.75" />
          <path class="brow" d="M136 77.5L148 80.5" />
        </g>
        <path class="crate" d="M172 80h15v15h-15zM172 80l15 15M187 80l-15 15" />
      </g>
      <path class="water" :d="WAVE" />
      <path class="water" d="M54 110q11.5-8 23 0t23 0t23 0t23 0" />
    </svg>
    <h2 class="word-type">{{ oderian('Nēlam esti qad se weirē') }}</h2>
    <p class="translation" lang="en">Something went wrong</p>
    <p v-if="connection.lost" class="about">The dictionary cannot be reached at the moment. There is nothing you need to do: this will load by itself as soon as the connection is back.</p>
    <template v-else>
      <p class="about">This could not be loaded. It is not your doing, and usually passes: wait a moment, then try again.</p>
      <button type="button" class="btn btn-primary" @click="emit('retry')">Try again</button>
    </template>
    <p v-if="error.status || connection.lost" class="code">{{ error.status ? `Error ${error.status}` : 'No connection' }}</p>
  </div>
  <p v-else class="load-message" role="alert">{{ error.message }}</p>
</template>

<style scoped>
/* centred, with a picture: unlike anything the dictionary shows when all is well */
.load-error {
  container-type: inline-size; /* the title is as large as the place it is in allows */
  width: 100%;
  padding-block: 1.5rem 2rem;
  text-align: center;
}
svg {
  width: 12.5rem;
  max-width: 100%;
  margin: 0 auto 1.25rem;
  fill: none;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.boat {
  transform: rotate(-17deg);
  transform-origin: 100px 84px;
  animation: sink 5s ease-in-out infinite alternate;
}
.line { stroke: var(--color-ink); stroke-width: 4; }
.sail { fill: var(--color-page); stroke: var(--color-rubric); stroke-width: 3; }
.stripe { stroke: var(--color-rubric); stroke-width: 7; stroke-linecap: butt; }
.hull { fill: var(--color-ink); }
.eye { fill: var(--color-page); }
.pupil { fill: var(--color-ink); }
.brow { stroke: var(--color-page); stroke-width: 2; }
.crate {
  stroke: var(--color-ink-soft);
  stroke-width: 2.5;
  transform: rotate(14deg);
  transform-origin: 179px 88px;
}
.water { stroke: var(--color-accent); stroke-width: 5; }
@keyframes sink {
  to { transform: translateY(4px) rotate(-22deg); }
}
@media (prefers-reduced-motion: reduce) {
  .boat { animation: none; }
}
h2 {
  margin-bottom: 0.125rem;
  font-size: clamp(1.5rem, 7cqi, 2rem);
  line-height: 1.1;
  text-wrap: balance;
  &::first-letter { color: var(--color-rubric); }
}
.translation {
  margin-bottom: 1rem;
  font-size: 1.125rem;
  font-style: italic;
  color: var(--color-ink-soft);
}
.about {
  max-width: 30rem;
  margin-inline: auto;
  text-wrap: balance;
}
.btn {
  margin-top: 1.25rem;
}
.code {
  margin-top: 1.25rem;
  font-size: 0.8125rem;
  color: var(--color-ink-soft);
}
.load-message {
  margin-block: 1rem;
  color: var(--color-ink-soft);
}
</style>
