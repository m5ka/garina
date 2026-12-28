<script setup>
import { computed } from 'vue'
import { store, tagById, period } from '../lib/store.js'
import { formatDate } from '../lib/format.js'
import { oderian } from '../lib/settings.js'
import { safeUrl } from '../lib/wiktionary.js'
import PeriodTimeline from './PeriodTimeline.vue'
import GlossText from './GlossText.vue'
import VarietyBadge from './VarietyBadge.vue'

const props = defineProps({
  gloss: Object,
  number: String,
  entryPeriod: String,
  entryDate: String,
})

const p = computed(() => period(props.gloss.first_period))
const lastP = computed(() => (props.gloss.last_period ? period(props.gloss.last_period) : null))
const periodText = computed(() => {
  if (!p.value) return ''
  if (!lastP.value) return props.gloss.first_period === props.entryPeriod ? '' : `from the ${p.value.name} period`
  if (lastP.value.slug === p.value.slug) return `${p.value.name} only`
  return `${p.value.name} to ${lastP.value.name}`
})
const archaic = computed(() => !!props.gloss.last_period)
</script>

<template>
  <li class="sense" :class="[`period-${gloss.first_period}`, { archaic }]">
    <div class="sense-head">
      <span class="num mono">{{ number }}</span>
      <span class="emoji" aria-hidden="true">{{ gloss.emoji }}</span>
      <div class="sense-body">
        <p class="sense-text">
          <VarietyBadge v-for="v in gloss.varieties" :key="v.id" :variety="v" :title="`Only in ${v.name}, a variety of Oderian`" class="sense-variety" />
          <span v-for="l in gloss.labels" :key="l.name" class="gloss-label" :class="`kind-${l.kind}`">({{ l.name }}) </span>
          <GlossText :text="gloss.text" />
        </p>
        <div class="sense-meta">
          <span v-if="periodText" class="period-pill" :title="`${p.name}: ${p.description}`">
            <PeriodTimeline :first="gloss.first_period" :last="gloss.last_period" />
            {{ periodText }}
          </span>
          <RouterLink
            v-for="t in gloss.tags"
            :key="t"
            :to="{ name: 'lexicon', query: { tag: t } }"
            class="topic"
          >{{ tagById(t)?.emoji }} {{ tagById(t)?.name }}</RouterLink>
          <span v-if="gloss.date_added && gloss.date_added !== entryDate" class="coined" :title="`This sense was added on ${formatDate(gloss.date_added, 'long')}`">
            sense coined {{ formatDate(gloss.date_added) }}
          </span>
        </div>
        <p v-if="gloss.note" class="note">{{ gloss.note }}</p>
        <p v-if="gloss.origin" class="origin"><span class="k">sense origin</span> {{ gloss.origin }}</p>
        <ul v-if="gloss.examples.length" class="examples">
          <li v-for="ex in gloss.examples" :key="ex.id">
            <p class="ex-text">{{ oderian(ex.text) }}</p>
            <p v-if="ex.translation" class="ex-tr">‘{{ ex.translation }}’</p>
            <p v-if="ex.note" class="ex-note">{{ ex.note }}</p>
          </li>
        </ul>
        <ul v-if="gloss.citations.length" class="examples citations" aria-label="Citations">
          <li v-for="c in gloss.citations" :key="c.id">
            <p class="cit-source">
              <template v-if="c.date"><strong>{{ c.date }}</strong>, </template>
              <template v-if="c.author">{{ c.author }}, </template>
              <a v-if="safeUrl(c.url)" :href="safeUrl(c.url)" target="_blank" rel="noopener noreferrer" title="Open the source (in a new tab)"><cite>{{ c.source }}</cite></a>
              <cite v-else>{{ c.source }}</cite><template v-if="c.locator">, {{ c.locator }}</template>
            </p>
            <blockquote class="ex-text">{{ oderian(c.text) }}</blockquote>
            <p v-if="c.translation" class="ex-tr">‘{{ c.translation }}’</p>
            <p v-if="c.note" class="ex-note">{{ c.note }}</p>
          </li>
        </ul>
      </div>
    </div>
    <ol v-if="gloss.subsenses.length" class="subsenses">
      <GlossItem
        v-for="(s, i) in gloss.subsenses"
        :key="s.id"
        :gloss="s"
        :number="`${number}${String.fromCharCode(97 + i)}`"
        :entry-period="gloss.first_period"
        :entry-date="entryDate"
      />
    </ol>
  </li>
</template>

<style scoped lang="scss">
.sense {
  list-style: none;
  padding: 0.75rem 0;
  border-top: 1px solid var(--cds-border-subtle-01);
}
.subsenses {
  margin: 0.25rem 0 0 2.25rem;
  padding: 0;
}
.subsenses .sense {
  border-top: 0;
  padding: 0.375rem 0;
}
.sense-head {
  display: flex;
  gap: 0.5rem;
  align-items: flex-start;
  border-left: 3px solid var(--period);
  padding-left: 0.75rem;
}
.archaic .sense-text {
  color: var(--cds-text-secondary);
}
.num {
  color: var(--cds-text-helper);
  font-size: 0.75rem;
  min-width: 1.25rem;
  padding-top: 0.2rem;
}
.emoji {
  font-size: 1.25rem;
  line-height: 1.4;
  width: 1.75rem;
  text-align: center;
  flex: 0 0 auto;
}
.sense-body {
  flex: 1;
  min-width: 0;
}
.sense-text {
  font-size: 1rem;
  line-height: 1.5;
}
.sense-variety {
  margin-right: 0.375rem;
}
.sense-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 0.25rem 0.75rem;
  align-items: center;
  margin-top: 0.25rem;
  font-size: 0.75rem;
  color: var(--cds-text-secondary);
}
.sense-meta:empty {
  display: none;
}
.period-pill {
  display: inline-flex;
  gap: 0.375rem;
  align-items: center;
  color: var(--period);
  font-weight: 600;
}
.topic {
  text-decoration: none;
  color: var(--cds-text-secondary);
  background: var(--cds-layer-02, var(--cds-layer-01));
  border: 1px solid var(--cds-border-subtle-01);
  border-radius: 1rem;
  padding: 0 0.5rem;
}
.topic:hover {
  color: var(--cds-link-primary);
  border-color: currentColor;
}
.coined {
  font-family: var(--garina-mono);
}
.note {
  margin-top: 0.25rem;
  color: var(--cds-text-secondary);
  white-space: pre-line;
  font-size: 0.875rem;
}
.origin {
  margin-top: 0.25rem;
  font-size: 0.875rem;
  color: var(--cds-text-secondary);
}
.k {
  font-size: 0.6875rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--cds-text-helper);
  margin-right: 0.25rem;
}
.examples {
  margin-top: 0.5rem;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}
.examples li {
  padding: 0.5rem 0.75rem;
  background: var(--cds-layer-01);
  border-left: 2px solid var(--cds-border-strong-01);
}
.citations li {
  border-left-color: var(--period);
}
.cit-source {
  color: var(--cds-text-secondary);
  font-size: 0.8125rem;
  overflow-wrap: anywhere;
}
/* passages can be several lines, of verse or an inscription */
.citations .ex-text,
.citations .ex-tr {
  margin: 0;
  white-space: pre-line;
}
.citations .ex-text {
  font-size: 1rem;
  line-height: 1.5;
}
.ex-text {
  font-family: var(--garina-serif);
  font-style: italic;
}
.ex-tr {
  color: var(--cds-text-secondary);
  font-size: 0.875rem;
}
.ex-note {
  color: var(--cds-text-helper);
  font-size: 0.75rem;
}
</style>
