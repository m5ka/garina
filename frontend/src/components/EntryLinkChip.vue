<script setup>
import { superscript } from '../lib/format.js'
import { oderian } from '../lib/settings.js'
defineProps({ link: Object })
</script>

<template>
  <RouterLink :to="{ name: 'entry', params: { id: link.id } }" class="link-chip">
    <strong>{{ oderian(link.headword) }}{{ superscript(link.homonym) }}</strong>
    <span class="g">{{ link.gloss }}</span>
  </RouterLink>
</template>

<style scoped>
.link-chip {
  display: inline-flex;
  gap: 0.5rem;
  align-items: baseline;
  padding: 0.25rem 0.5rem;
  border: 1px solid var(--cds-border-subtle-01);
  background: var(--cds-layer-01);
  color: var(--cds-text-primary);
  text-decoration: none;
  max-width: 100%;
}
.link-chip:hover { background: var(--cds-layer-hover-01); }
.link-chip strong { color: var(--cds-link-primary); font-family: var(--garina-serif); }
.g {
  color: var(--cds-text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
