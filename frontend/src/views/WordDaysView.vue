<script setup>
// The words of the days, for editors: queue one for a day to come, or replace today's. Days without
// one get a word by themselves.
import { computed, onMounted, ref } from 'vue'
import { api } from '../lib/api.js'
import { oderianDate, ordinalEnding } from '../lib/calendar.js'
import { DUSK_HOUR, nightAt, nightDate, nightOf } from '../lib/night.js'
import { toast } from '../lib/store.js'
import { oderian, respelled } from '../lib/settings.js'
import { superscript } from '../lib/format.js'
import GlossText from '../components/GlossText.vue'
import LoadError from '../components/LoadError.vue'

const days = ref(null)
const error = ref(null)
const day = ref('')
const chosen = ref(null)
const busy = ref(false)

const tonight = () => nightDate(nightAt(new Date()))
const iso = (d) => d.toISOString().slice(0, 10)
const later = (date, n) => { const d = new Date(`${date}T00:00:00Z`); d.setUTCDate(d.getUTCDate() + n); return iso(d) }
function nextFree() {
  const taken = new Set(days.value.upcoming.map((d) => d.date))
  let d = later(days.value.today, 1)
  while (taken.has(d)) d = later(d, 1)
  return d
}
async function load() {
  error.value = null
  try {
    days.value = await api.get('/word-of-the-day', { night: tonight() })
    day.value = nextFree()
  } catch (e) {
    error.value = e
  }
}
onMounted(load)

const findWords = async (q) => (await api.get('/lookup', { q, limit: 12, respelled: respelled.value }))
  .map((r) => ({ value: r.id, label: r.headword + superscript(r.homonym), hint: r.gloss, serif: true, entry: r }))
const replaced = computed(() => days.value?.upcoming.find((d) => d.date === day.value))
const wordOf = (w) => oderian(w.headword) + superscript(w.homonym)
const dateOf = (date) => (date === days.value.today ? 'Now' : new Date(`${date}T00:00:00`).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'long', year: 'numeric' }))

function oderianOf(day) {
  const { night, month } = oderianDate(nightOf(day))
  return oderian(`${night}${ordinalEnding(night)} ${month.genitive}`)
}

async function change(fn, done) {
  if (busy.value) return
  busy.value = true
  try {
    days.value = await fn()
    toast(done)
    return true
  } catch (e) {
    toast('Not saved', { kind: 'error', subtitle: e.message })
  } finally {
    busy.value = false
  }
}
async function queue() {
  if (!chosen.value || !day.value) return
  if (await change(() => api.put(`/word-of-the-day/${day.value}?night=${tonight()}`, { entry_id: chosen.value.id }), 'Word queued')) {
    chosen.value = null
    day.value = nextFree()
  }
}
const remove = (d) => change(() => api.delete(`/word-of-the-day/${d.date}?night=${tonight()}`), d.date === days.value.today ? 'There is another word now' : 'Word removed')
</script>

<template>
  <div class="page">
    <h1 class="title-1">Word of the day</h1>
    <p class="lead">Every day gets a word by itself. Queue one here for a day that should have a particular word. The word changes with the Oderian date, at dusk ({{ DUSK_HOUR }}:00 by each visitor’s clock): that of the 5th is shown from dusk on the 5th until dusk on the 6th.</p>
    <LoadError v-if="error" :error="error" @retry="load" />
    <div v-else-if="!days" class="skeleton" role="status" aria-label="Loading"></div>
    <template v-else>
      <form @submit.prevent="queue">
        <div class="field-row">
          <div class="wide">
            <label class="label" for="day-word">Word</label>
            <p v-if="chosen" class="picked"><span class="word-type">{{ wordOf(chosen) }}</span> <GlossText :text="chosen.gloss" /> <button type="button" class="btn-link" @click="chosen = null">Change</button></p>
            <AppCombobox v-else id="day-word" :search="findWords" clear-on-pick placeholder="Type an Oderian word" @pick="(o) => (chosen = o.entry)" />
          </div>
          <div>
            <label class="label" for="day-date">From dusk on</label>
            <input id="day-date" v-model="day" type="date" class="input" :min="days.today" :max="later(days.today, 730)" required />
          </div>
          <button type="submit" class="btn btn-primary submit" :disabled="!chosen || !day || busy">{{ replaced ? 'Replace word' : 'Queue word' }}</button>
        </div>
        <p v-if="replaced" class="help">This day has <span class="word-type">{{ wordOf(replaced.word) }}</span>, which will be replaced.</p>
      </form>

      <section v-for="part in [{ title: 'Now and queued', rows: days.upcoming, open: true }, { title: 'Last days', rows: days.past }]" :key="part.title">
        <template v-if="part.rows.length">
          <h2 class="title-2">{{ part.title }}</h2>
          <table class="sheet">
            <tbody>
              <tr v-for="d in part.rows" :key="d.date">
                <td class="date"><span class="mono">{{ dateOf(d.date) }}</span><br><span class="word-type">{{ oderianOf(d.date) }}</span></td>
                <td><RouterLink :to="{ name: 'entry', params: { id: d.word.id } }" class="word-type">{{ wordOf(d.word) }}</RouterLink> <span class="gloss"><GlossText :text="d.word.gloss" /></span></td>
                <td class="how">{{ d.queued ? 'queued' : '' }}</td>
                <td v-if="part.open" class="act"><button type="button" class="btn btn-sm" :disabled="busy" @click="remove(d)">{{ d.date === days.today ? 'Another word' : 'Remove' }}</button></td>
              </tr>
            </tbody>
          </table>
        </template>
      </section>
    </template>
  </div>
</template>

<style scoped>
.page {
  max-width: 56rem;
  margin: 0 auto;
  padding: 2.5rem 1.25rem 4rem;
}
.lead { margin: 0.5rem 0 1.5rem; max-width: 42rem; color: var(--color-ink-soft); }
.submit { flex: none; }
.picked {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0 0.625rem;
  min-height: var(--spacing-control);
  .word-type { font-size: 1.375rem; }
}
section { margin-top: 2.5rem; }
h2 { margin-bottom: 0.5rem; }
td .word-type { margin-right: 0.375rem; font-size: 1.25rem; }
.date { width: 12rem; white-space: nowrap; }
.gloss,
.how { color: var(--color-ink-soft); }
.act { width: 1%; text-align: right; white-space: nowrap; }
@media (max-width: 40rem) {
  .date { width: 6rem; white-space: normal; }
  .how { display: none; }
}
</style>
