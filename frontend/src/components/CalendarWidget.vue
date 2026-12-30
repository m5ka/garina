<script setup>
// The Oderian date and the moon, with the common date and the time below.
import { computed, ref } from 'vue'
import { WEEKS, moonPhase, oderianDate, ordinalEnding, season, timeOfDay } from '../lib/calendar.js'
import { DUSK_HOUR, nightAt, useNow } from '../lib/night.js'
import { oderian } from '../lib/settings.js'
import AppIcon from './AppIcon.vue'
import AppModal from './AppModal.vue'

const now = useNow()
const night = computed(() => nightAt(now.value))
const date = computed(() => oderianDate(night.value))
const moon = computed(() => moonPhase(now.value))
const names = computed(() => [
  { label: 'Week', ...date.value.week },
  { label: 'Night', ...date.value.weekNight },
  { label: 'Time', ...timeOfDay(now.value) },
  { label: 'Season', ...season(night.value) },
].filter((n) => n.name))
const english = computed(() => {
  const n = date.value.night
  const ending = (n > 10 && n < 14) ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] ?? 'th'
  return `${n}${ending} night of the ${date.value.month.meaning}`
})
const explaining = ref(false) // how the calendar works
const common = computed(() => now.value.toLocaleDateString('en-GB', { dateStyle: 'full' }))
const time = computed(() => now.value.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' }))
</script>

<template>
  <section class="calendar" aria-labelledby="calendar-title">
    <header>
      <h2 id="calendar-title" class="title-3">Oderian calendar</h2>
      <button type="button" class="btn btn-icon" aria-label="How the calendar works" title="How the calendar works" aria-haspopup="dialog" @click="explaining = true"><AppIcon name="Information" :size="24" /></button>
    </header>
    <div class="night">
      <p class="date word-type">
        <span class="number">{{ date.night }}</span>{{ oderian(ordinalEnding(date.night)) }}{{ ' ' }}
        <RouterLink :to="{ name: 'entry', params: { id: date.month.entry } }">{{ oderian(date.month.genitive) }}</RouterLink>
      </p>
      <!-- (its phase is not written below it: next to the name of the week, that would confuse) -->
      <span class="moon" role="img" :aria-label="`The moon now: ${moon.name}`">{{ moon.emoji }}</span>
    </div>
    <p class="english"><span v-if="date.month.emoji" aria-hidden="true">{{ date.month.emoji }}&nbsp;</span>{{ english }}</p>
    <dl>
      <div v-for="n in names" :key="n.label">
        <dt>{{ n.label }}</dt>
        <dd>
          <RouterLink :to="{ name: 'entry', params: { id: n.entry } }" class="word-type">{{ oderian(n.name) }}</RouterLink>
          <span class="meaning"><span v-if="n.emoji" aria-hidden="true">{{ n.emoji }}&nbsp;</span>{{ n.meaning }}</span>
        </dd>
      </div>
    </dl>
    <div class="note">
      <p><time :datetime="now.toISOString()">{{ common }}, {{ time }}</time></p>
      <p>The Oderian date changes at dusk.</p>
    </div>
    <AppModal :open="explaining" size="sm" title="How the calendar works" @close="explaining = false">
      <div class="explanation">
        <p>The Oderian calendar follows the moon, and counts nights rather than days. Each month begins at the new moon and has 29 or 30 nights.</p>
        <p>A month has four weeks of seven or eight nights, named after the phases of the moon: <template v-for="(w, i) in WEEKS" :key="w.name">{{ ['', ', ', ', ', ' and '][i] }}<span class="word-type">{{ oderian(w.name) }}</span> ({{ w.meaning }})</template>.</p>
        <p>The last month, <span class="word-type">{{ oderian('jeqlā') }}</span>, is always the one with the winter solstice. To keep it there, some years have a thirteenth month before it: <span class="word-type">{{ oderian('qeqlikas') }}</span>, the wheel moon.</p>
        <h3 class="title-3">Why the moon and the week can differ</h3>
        <p>The picture shows the moon as it really is now. The weeks always begin on the same nights of the month, which the real moon does not keep to exactly, so it can be a night or two ahead or behind.</p>
        <h3 class="title-3">When is dusk?</h3>
        <p>A new date begins at dusk. For simplicity, this site takes that to be {{ DUSK_HOUR }}:00 by your clock, all year round.</p>
      </div>
    </AppModal>
  </section>
</template>

<style scoped>
.calendar {
  container-type: inline-size;
  display: flex;
  flex-direction: column;
  padding: 1.75rem 2rem;
  border-radius: 2rem;
  background: light-dark(#ebe7d3, #2b2f3d);
}
header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  .btn {
    margin: -0.625rem -0.75rem -0.625rem 0; /* its icon in line with the edge */
    translate: 0 -2px; /* and with the letters, which stand a little above the middle of their line */
  }
}
.night {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
  margin-top: 0.75rem;
}
.date {
  font-size: 2.5rem;
  line-height: 1.1;
  a {
    display: block;
    color: inherit;
    text-decoration: none;
    &:hover { text-decoration: underline; text-decoration-thickness: 0.05em; }
  }
}
.number {
  margin-right: 0.02em;
  font-family: var(--font-text);
  font-size: 5.5rem;
  font-weight: 500;
  font-variant-numeric: lining-nums;
  line-height: 0.95;
}
.english { margin-top: 0.5rem; }
.moon {
  flex: none;
  width: 6.5rem;
  font-size: 4.5rem;
  line-height: 5.25rem;
  text-align: center;
}
dl {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 0.25rem 1rem;
  margin-block: 1rem;
  > div {
    display: grid;
    grid-column: 1 / -1;
    grid-template-columns: subgrid;
    align-items: baseline;
  }
}
dt { color: var(--color-ink-soft); }
dd {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0 0.625rem;
  a {
    color: inherit;
    font-size: 1.5rem;
    line-height: 1.25;
    text-decoration: none;
    &:hover { text-decoration: underline; }
  }
}
.meaning { color: var(--color-ink-soft); }
.note {
  margin-top: auto;
  color: var(--color-ink-soft);
  font-size: 0.875rem;
}
.explanation {
  display: grid;
  gap: 0.625rem;
  .word-type { font-size: 1.1875em; line-height: 1; }
  h3 { margin-top: 0.625rem; }
}
/* room for the longest month, kerublēntes, next to the moon */
@container (max-width: 18rem) {
  .night { gap: 0.5rem; }
  .date { font-size: 1.75rem; }
  .number { font-size: 4.25rem; }
  .moon { width: 4.25rem; font-size: 3.25rem; line-height: 3.75rem; }
}
</style>
