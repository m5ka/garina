<script setup>
// Cognates of an entry as a tree: Proto-Celtic *abūl, and under it Welsh afal …
// Forms link to Wiktionary (or a custom page) in a new tab, unless Wiktionary is known to have
// no page for them; languages link to the word list.
import CdsIcon from './CdsIcon.vue'

defineProps({
  nodes: { type: Array, required: true }, // [{ cognate, children: [...] }]
})
</script>

<template>
  <ul class="cognates">
    <li v-for="n in nodes" :key="n.cognate.id">
      <span class="cognate">
        <RouterLink
          class="lang"
          :to="{ name: 'lexicon', query: { cognate: n.cognate.language_id } }"
          :title="`Other words with ${n.cognate.language} cognates`"
        >{{ n.cognate.language }}</RouterLink>
        <a
          v-if="n.cognate.link && n.cognate.page !== 'missing'"
          class="form"
          :href="n.cognate.link"
          target="_blank"
          rel="noopener noreferrer"
          :title="n.cognate.url ? n.cognate.link : `${n.cognate.form} on Wiktionary`"
        >{{ n.cognate.form }}<CdsIcon name="Launch" class="ext" /><span class="visually-hidden"> (opens in a new tab)</span></a>
        <span v-else class="form" :title="n.cognate.page === 'missing' ? 'Wiktionary has no page for this yet' : null">{{ n.cognate.form }}</span>
        <span v-if="n.cognate.gloss" class="gloss">“{{ n.cognate.gloss }}”</span>
      </span>
      <CognateList v-if="n.children.length" :nodes="n.children" class="nested" />
    </li>
  </ul>
</template>

<style scoped>
.cognates {
  list-style: none;
  margin: 0;
  padding: 0;
}
.cognates > li {
  padding: 0.1875rem 0;
}
.nested {
  margin: 0.1875rem 0 0 0.375rem;
  padding-left: 1rem;
  border-left: 1px solid var(--cds-border-subtle-01);
}
.cognate {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: baseline;
  column-gap: 0.5rem;
  line-height: 1.5;
}
.lang {
  font-variant: small-caps;
  text-transform: lowercase;
  letter-spacing: 0.03em;
  color: var(--cds-text-secondary);
  text-decoration: none;
}
.lang:hover {
  color: var(--cds-link-primary);
  text-decoration: underline;
}
.form {
  font-family: var(--garina-serif);
  font-style: italic;
  font-size: 1rem;
  color: var(--cds-link-primary);
  text-decoration: none;
}
span.form {
  color: var(--cds-text-primary);
}
a.form:hover {
  text-decoration: underline;
}
.lang:focus-visible,
.form:focus-visible {
  outline: 2px solid var(--cds-focus);
  outline-offset: 1px;
}
.ext {
  width: 0.75rem;
  height: 0.75rem;
  margin-left: 0.1875rem;
  vertical-align: 0.05em;
  opacity: 0.7;
}
.gloss {
  color: var(--cds-text-secondary);
  font-size: 0.875rem;
}
</style>
