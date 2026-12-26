<script setup>
import { computed, onMounted, ref } from 'vue'
import { api } from '../lib/api.js'
import { store } from '../lib/store.js'
import { formatYear } from '../lib/format.js'
import { oderian } from '../lib/settings.js'
import CdsIcon from '../components/CdsIcon.vue'

const stats = ref(null)
onMounted(async () => {
  stats.value = await api.get('/stats')
})

const periodCounts = computed(() =>
  store.meta.periods.map((p) => ({ ...p, count: stats.value?.by_period.find((b) => b.slug === p.slug)?.count ?? 0 })),
)
const maxPeriod = computed(() => Math.max(1, ...periodCounts.value.map((p) => p.count)))

// Words coined per month, filling in empty months so the timeline is honest.
const months = computed(() => {
  const data = stats.value?.words_per_month ?? []
  if (!data.length) return []
  const counts = new Map(data.map((d) => [d.month, d.count]))
  const out = []
  let [y, m] = data[0].month.split('-').map(Number)
  const [ey, em] = data[data.length - 1].month.split('-').map(Number)
  while (y < ey || (y === ey && m <= em)) {
    const key = `${y}-${String(m).padStart(2, '0')}`
    out.push({ month: key, count: counts.get(key) || 0 })
    m += 1
    if (m > 12) { m = 1; y += 1 }
  }
  return out
})
const maxMonth = computed(() => Math.max(1, ...months.value.map((m) => m.count)))
const monthLabel = (key) => new Date(key + '-01T00:00:00').toLocaleDateString('en-GB', { month: 'short', year: 'numeric' })
const total = computed(() => months.value.reduce((a, b) => a + b.count, 0))
</script>

<template>
  <div class="page">
    <h1 class="title">The Oderian dictionary</h1>
    <p class="lead">
      Oderian is a fictional western Indo-European language. It took shape in the 6th century BC as the koiné of a trading
      culture on the river Oder, where speakers of early Celtic, Germanic and Balto-Slavic met, and grew into the language
      of a distinct Oderian people. They wrote it in a variation of the Etruscan alphabet, and the writings of the
      traveller {{ oderian('Glatēs') }} in the 4th century BC set its literary standard.
    </p>
    <p class="lead">
      Classical Oderian died out as a living language at the end of the 1st century BC, but its written tradition carried
      on. The Bible was translated into Oderian in the 5th century AD, medieval writers used it for translations and
      original works, and it has since been revived as modern Neo-Oderian.
    </p>
    <p class="lead">
      This dictionary collects words from all of these periods, and shows when each meaning was in use. Read more about the
      <a href="https://wadgaris.org/language/" rel="noopener">language</a> and its
      <a href="https://wadgaris.org/history/" rel="noopener">history</a> at wadgaris.org.
    </p>

    <div v-if="stats" class="tiles">
      <div class="tile"><span class="big">{{ stats.entries.toLocaleString('en-GB') }}</span><span>entries</span></div>
      <div class="tile"><span class="big">{{ stats.glosses.toLocaleString('en-GB') }}</span><span>meanings</span></div>
      <div class="tile"><span class="big">{{ store.meta.tags.length }}</span><span>topics</span></div>
    </div>

    <section>
      <h2 class="cds--type-heading-03">Periods</h2>
      <table class="periods">
        <thead><tr><th>period</th><th>dates</th><th colspan="2">words first attested</th></tr></thead>
        <tbody>
          <tr v-for="p in periodCounts" :key="p.slug" :class="`period-${p.slug}`">
            <td><RouterLink :to="{ name: 'lexicon', query: { origin: p.slug } }">{{ p.emoji }} {{ p.name }}</RouterLink></td>
            <td class="mono">{{ formatYear(p.start_year) }} – {{ formatYear(p.end_year) }}</td>
            <td class="num mono">{{ p.count.toLocaleString('en-GB') }}</td>
            <td class="bar-cell"><span class="bar" :style="{ width: (p.count / maxPeriod) * 100 + '%' }"></span></td>
          </tr>
        </tbody>
      </table>
    </section>

    <section v-if="store.meta.varieties.length || store.session.editor">
      <h2 class="cds--type-heading-03">Varieties</h2>
      <p class="sub">Some words or meanings belong to a variety of Oderian beside the standard language, or have another form in it.</p>
      <ul v-if="store.meta.varieties.length" class="varieties">
        <li v-for="v in store.meta.varieties" :key="v.id">
          <RouterLink :to="{ name: 'variety', params: { slug: v.slug } }">{{ v.name }}</RouterLink>
          <span class="mono count">{{ v.entry_count.toLocaleString('en-GB') }} {{ v.entry_count === 1 ? 'word' : 'words' }}</span>
          <p v-if="v.excerpt">{{ v.excerpt }}</p>
        </li>
      </ul>
      <RouterLink v-if="store.session.editor" :to="{ name: 'variety-new' }" class="cds--btn cds--btn--tertiary cds--btn--sm">Add a variety&nbsp;<CdsIcon name="Add" /></RouterLink>
    </section>

    <section v-if="months.length">
      <h2 class="cds--type-heading-03">How the lexicon grew</h2>
      <p class="sub">Words coined per month, from the first entry ({{ monthLabel(months[0].month) }}) to now: {{ total.toLocaleString('en-GB') }} dated words in all.</p>
      <div class="chart" role="img" :aria-label="`Bar chart of words coined per month, peaking at ${maxMonth} in one month`">
        <div v-for="m in months" :key="m.month" class="col" :title="`${monthLabel(m.month)}: ${m.count} words`">
          <span class="colbar" :style="{ height: (m.count / maxMonth) * 100 + '%' }"></span>
        </div>
      </div>
      <div class="axis mono">
        <span>{{ monthLabel(months[0].month) }}</span>
        <span>{{ monthLabel(months[months.length - 1].month) }}</span>
      </div>
    </section>

    <section>
      <h2 class="cds--type-heading-03">Reading an entry</h2>
      <dl class="legend">
        <dt>𐌀𐌁𐌂</dt><dd>The word in the Etruscan alphabet (rasnas), generated from the spelling.</dd>
        <dt>Period bar</dt><dd>Filled cells show the periods in which the word or meaning is attested. A meaning newer than the word itself is marked with its period.</dd>
        <dt>(poetic)</dt><dd>Labels before a meaning describe its register, connotation, grammar or variety.</dd>
        <dt>Varieties</dt><dd>A variety’s name below a word shows that the word belongs to it, or what its form is there; before a meaning, that only that variety has it. The name leads to a page about it. The word list can be shown in a variety: choose it among the filters.</dd>
        <dt>[+DAT]</dt><dd>Grammatical notes in brackets, such as the case a word takes.</dd>
        <dt>Search</dt><dd>Search for Oderian words or English meanings; accents are optional. Press <kbd>/</kbd> to jump to the search box and use the arrow keys to move through results.</dd>
      </dl>
    </section>
  </div>
</template>

<style scoped lang="scss">
.page {
  max-width: 56rem;
  margin: 0 auto;
  padding: 2.5rem 1.5rem 4rem;
}
.title {
  font-family: var(--garina-serif);
  font-size: 2.625rem;
  font-weight: 600;
}
.lead {
  margin: 1rem 0 2rem;
  font-size: 1.125rem;
  line-height: 1.6;
  max-width: 44rem;
}
.tiles {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(10rem, 1fr));
  gap: 1px;
  background: var(--garina-grid-line);
  border: 1px solid var(--garina-grid-line);
  margin-bottom: 3rem;
}
.tile {
  background: var(--cds-layer-01);
  padding: 1rem 1.25rem;
  display: flex;
  flex-direction: column;
  color: var(--cds-text-secondary);
}
.big {
  font-size: 2rem;
  font-weight: 300;
  color: var(--cds-text-primary);
}
section {
  margin-bottom: 3rem;
}
h2 {
  margin-bottom: 0.75rem;
}
.sub {
  color: var(--cds-text-secondary);
  margin-bottom: 1rem;
}
.periods {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.875rem;
}
.periods th,
.periods td {
  border: 1px solid var(--garina-grid-line);
  padding: 0.375rem 0.75rem;
  text-align: left;
}
.periods th {
  background: var(--garina-gutter);
  font-weight: 600;
}
.num {
  text-align: right !important;
  width: 5rem;
}
.bar-cell {
  width: 40%;
}
.bar {
  display: block;
  height: 0.75rem;
  background: var(--period);
}
.varieties {
  margin: 0 0 1rem;
  padding: 0;
  list-style: none;
  li {
    padding: 0.625rem 0;
    border-top: 1px solid var(--garina-grid-line);
  }
  .count {
    margin-left: 0.5rem;
    font-size: 0.75rem;
    color: var(--cds-text-helper);
  }
  p {
    margin-top: 0.125rem;
    font-size: 0.875rem;
    color: var(--cds-text-secondary);
  }
}
.chart {
  display: flex;
  align-items: flex-end;
  gap: 2px;
  height: 12rem;
  padding: 0.5rem;
  background: var(--cds-layer-01);
  border-bottom: 1px solid var(--cds-border-strong-01);
}
.col {
  flex: 1;
  height: 100%;
  display: flex;
  align-items: flex-end;
}
.col:hover .colbar {
  background: var(--cds-link-primary-hover, #0043ce);
}
.colbar {
  display: block;
  width: 100%;
  background: var(--cds-interactive, #0f62fe);
  min-height: 1px;
}
.axis {
  display: flex;
  justify-content: space-between;
  font-size: 0.75rem;
  color: var(--cds-text-helper);
  margin-top: 0.25rem;
}
.legend {
  display: grid;
  grid-template-columns: 8rem 1fr;
  gap: 0.75rem 1.5rem;
}
.legend dt {
  font-weight: 600;
}
.legend dt:first-child {
  font-family: var(--garina-etruscan);
}
kbd {
  font-family: var(--garina-mono);
  border: 1px solid var(--cds-border-strong-01);
  padding: 0 0.25rem;
}
</style>
