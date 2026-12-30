<script setup>
import { glossParts } from '../lib/format.js'
defineProps({ text: String })
</script>

<template>
  <span class="gloss-text"><template v-for="(p, i) in glossParts(text)" :key="i"><span v-if="p.grammar" class="grammar">{{ p.text }}</span><template v-else>{{ p.text }}</template></template></span>
</template>

<style scoped>
.grammar {
  color: var(--color-ink-faint);
  font-variant-caps: all-small-caps; /* unlike text-transform, copies as typed: ACC */
  letter-spacing: 0.03em;
}
</style>
