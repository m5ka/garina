<script setup>
import { glossParts } from '../lib/format.js'
defineProps({ text: String })
</script>

<template>
  <span class="gloss-text"><template v-for="(p, i) in glossParts(text)" :key="i"><span v-if="p.grammar" class="grammar-note" title="grammatical note">{{ p.text }}</span><template v-else>{{ p.text }}</template></template></span>
</template>
