<script setup>
import { computed } from 'vue'
import { store, tagById, period } from '../lib/store.js'
import { formatDate } from '../lib/format.js'
import { renderSentence } from '../lib/markdown.js'
import { oderian } from '../lib/settings.js'
import { safeUrl } from '../lib/wiktionary.js'
import PlayButton from './PlayButton.vue'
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
        <p v-if="gloss.origin" class="origin"><span class="k">origin</span> {{ gloss.origin }}</p>
        <ul v-if="gloss.examples.length" class="examples highlights">
          <li v-for="ex in gloss.examples" :key="ex.id">
            <div class="spoken">
              <p class="ex-text" v-html="renderSentence(oderian(ex.text))"></p>
              <PlayButton v-if="ex.recording" :recording="ex.recording" name="this sentence" />
            </div>
            <p v-if="ex.translation" class="ex-tr">‘<span v-html="renderSentence(ex.translation)"></span>’</p>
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
            <div class="spoken">
              <blockquote class="ex-text highlights" v-html="renderSentence(oderian(c.text))"></blockquote>
              <PlayButton v-if="c.recording" :recording="c.recording" name="this passage" />
            </div>
            <p v-if="c.translation" class="ex-tr highlights">‘<span v-html="renderSentence(c.translation)"></span>’</p>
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

<style scoped>
.sense {
  padding: 0.5rem 0;
}
.subsenses {
  margin: 0.25rem 0 0 2.25rem;
}
.subsenses .sense {
  padding: 0.375rem 0;
}
.sense-head {
  display: flex;
  gap: 0.5rem;
  align-items: flex-start;
}
.archaic .sense-text {
  color: var(--color-ink-soft);
}
.num {
  color: var(--period);
  font-size: 1.125rem;
  font-weight: 700;
  min-width: 1.25rem;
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
  font-size: 1.125rem;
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
  font-size: 0.875rem;
  color: var(--color-ink-soft);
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
  color: var(--color-ink-soft);
  background: var(--color-fill);
  border-radius: 1rem;
  padding: 0.0625rem 0.625rem;
}
.topic:hover {
  background: var(--color-fill-strong);
  color: var(--color-link);
}
.coined {
  font-family: var(--font-data);
}
.note {
  margin-top: 0.25rem;
  color: var(--color-ink-soft);
  white-space: pre-line;
  font-size: 0.875rem;
}
.origin {
  margin-top: 0.25rem;
  font-size: 0.875rem;
  color: var(--color-ink-soft);
}
.k {
  font-style: italic;
  color: var(--color-ink-faint);
  margin-right: 0.25rem;
}
.examples {
  margin-top: 0.5rem;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}
.examples li {
  padding: 0.625rem 1rem;
  border-radius: 1rem;
  background: var(--color-surface);
}
.cit-source {
  color: var(--color-ink-soft);
  font-size: 0.8125rem;
  overflow-wrap: anywhere;
}
/* passages can be several lines, of verse or an inscription */
.citations .ex-text,
.citations .ex-tr {
  margin: 0;
  white-space: pre-line;
}
.spoken {
  display: flex;
  align-items: flex-start;
  gap: 0.25rem;
  .ex-text { min-width: 0; }
  .play { margin-block: -0.1875rem; } /* no taller than its line */
}
.ex-text {
  font-size: 1.0625rem;
  font-weight: 500;
}
.ex-tr {
  color: var(--color-ink-soft);
  font-size: 0.875rem;
}
.ex-note {
  color: var(--color-ink-faint);
  font-size: 0.75rem;
}
</style>
