<script setup>
import { glossParts } from '../lib/format.js'
// A meaning: **bold** and *italics*, and its grammar abbreviations in small capitals.
defineProps({ text: String })
</script>

<template>
  <span class="gloss-text"><template v-for="(p, i) in glossParts(text)" :key="i"><component :is="p.strong ? 'strong' : p.em ? 'em' : 'span'" v-if="p.grammar || p.strong || p.em" :class="{ grammar: p.grammar, em: p.em }">{{ p.text }}</component><template v-else>{{ p.text }}</template></template></span>
</template>

<style scoped>
.em { font-style: italic; } /* for bold italics, which are a <strong> */
.grammar {
  color: var(--color-ink-faint);
  font-variant-caps: all-small-caps; /* unlike text-transform, copies as typed: ACC */
  letter-spacing: 0.03em;
}
</style>
