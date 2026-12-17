<script setup>
// Etymology text with links: words that are linked entries go to those entries; words in other
// languages that Wiktionary has a page for (found by the server: `external`) open that page.
import { computed } from 'vue'
import { superscript } from '../lib/format.js'
import CdsIcon from './CdsIcon.vue'

const props = defineProps({
  text: String,
  links: { type: Array, default: () => [] }, // linked entries
  external: { type: Array, default: () => [] }, // [{ start, end, form, language, url }]
})

function entryMatches(text) {
  if (!props.links.length) return []
  const byWord = new Map()
  for (const l of props.links) if (!byWord.has(l.headword)) byWord.set(l.headword, l)
  const words = [...byWord.keys()].sort((a, b) => b.length - a.length)
  // Letters in square brackets were left out of the derived word but belong to the linked one:
  // “w[i]- + jugatei” links wi-. So brackets may appear anywhere inside a linked word.
  const pattern = (w) => [...w].map((c) => `\\[?${c.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\]?`).join('')
  const re = new RegExp(`(?<![\\p{L}\\p{M}\\[\\]])(${words.map(pattern).join('|')})(?![\\p{L}\\p{M}\\[\\]])`, 'gu')
  return [...text.matchAll(re)]
    .map((m) => ({ start: m.index, end: m.index + m[0].length, link: byWord.get(unbracket(m[0])) }))
    .filter((m) => m.link)
}

const parts = computed(() => {
  const text = props.text || ''
  // positions from the server are checked against the text, in case it has changed since
  const outside = props.external
    .filter((w) => text.slice(w.start, w.end) === w.form)
    .map((w) => ({ start: w.start, end: w.end, wiki: w }))
  // a foreign word wins over an entry link in the same place
  const inside = entryMatches(text).filter((m) => !outside.some((w) => m.start < w.end && w.start < m.end))
  const spans = [...outside, ...inside].sort((a, b) => a.start - b.start)
  const out = []
  let last = 0
  for (const s of spans) {
    if (s.start < last) continue
    if (s.start > last) out.push({ text: text.slice(last, s.start) })
    out.push({ text: text.slice(s.start, s.end), link: s.link, wiki: s.wiki })
    last = s.end
  }
  if (last < text.length) out.push({ text: text.slice(last) })
  return out
})
const unbracket = (s) => s.replace(/[[\]]/g, '')
const unmentioned = computed(() => props.links.filter((l) => !unbracket(props.text || '').includes(l.headword)))
</script>

<template>
  <span class="etymology">
    <template v-for="(p, i) in parts" :key="i">
      <RouterLink v-if="p.link" :to="{ name: 'entry', params: { id: p.link.id } }" class="ety-link" :title="p.link.gloss">{{ p.text }}{{ superscript(p.link.homonym) }}</RouterLink>
      <a
        v-else-if="p.wiki"
        :href="p.wiki.url"
        class="wiki-link"
        target="_blank"
        rel="noopener noreferrer"
        :title="`${p.wiki.language} ${p.wiki.form} on Wiktionary`"
      >{{ p.text }}<CdsIcon name="Launch" class="ext" /><span class="visually-hidden"> ({{ p.wiki.language }} on Wiktionary, opens in a new tab)</span></a>
      <template v-else>{{ p.text }}</template>
    </template>
    <template v-if="unmentioned.length">
      <span class="see"> · see </span>
      <template v-for="(l, i) in unmentioned" :key="l.id">
        <RouterLink :to="{ name: 'entry', params: { id: l.id } }" class="ety-link" :title="l.gloss">{{ l.headword }}{{ superscript(l.homonym) }}</RouterLink><template v-if="i < unmentioned.length - 1">, </template>
      </template>
    </template>
  </span>
</template>

<style scoped>
.ety-link {
  font-weight: 600;
  text-decoration: none;
  border-bottom: 1px dotted currentColor;
}
.ety-link:hover { border-bottom-style: solid; }
/* words in other languages: like cognate forms (italic, link colour, a small “opens elsewhere” mark) */
.wiki-link {
  font-style: italic;
  color: var(--cds-link-primary);
  text-decoration: none;
}
.wiki-link:hover { text-decoration: underline; }
.wiki-link:focus-visible,
.ety-link:focus-visible {
  outline: 2px solid var(--cds-focus);
  outline-offset: 1px;
}
.ext {
  width: 0.6875rem;
  height: 0.6875rem;
  margin-left: 0.125rem;
  vertical-align: 0.05em;
  opacity: 0.7;
}
.see { color: var(--cds-text-secondary); }
</style>
