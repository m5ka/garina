<script setup>
import { superscript } from '../lib/format.js'
import { oderian } from '../lib/settings.js'
import GlossText from './GlossText.vue'
defineProps({ link: Object })
</script>

<template>
  <RouterLink :to="{ name: 'entry', params: { id: link.id } }" class="link-chip">
    <strong>{{ oderian(link.headword) }}{{ superscript(link.homonym) }}</strong>
    <span class="g"><GlossText :text="link.gloss" /></span>
  </RouterLink>
</template>

<style scoped>
.link-chip {
  display: inline-flex;
  gap: 0.5rem;
  align-items: baseline;
  padding: 0.25rem 0.875rem;
  border-radius: 1.125rem;
  background: var(--color-surface);
  color: var(--color-ink);
  text-decoration: none;
  max-width: 100%;
}
.link-chip:hover { background: var(--color-fill); }
.link-chip strong { color: var(--color-link); font-family: var(--font-word); font-size: 1.0625rem; font-weight: 500; }
.g {
  color: var(--color-ink-soft);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
