<script setup>
// “A Christmas Carol by Charles Dickens, translated by …”, the people linked to their pages.
import { computed } from 'vue'
import { byline } from '../lib/works.js'

const props = defineProps({
  work: { type: Object, required: true },
  here: { type: String, default: '' }, // the address of the author whose page this is on: not linked
})
const parts = computed(() => byline(props.work))
</script>

<template>
  <p v-if="parts.length"><template v-for="(part, i) in parts" :key="i"><RouterLink v-if="part.slug && part.slug !== here" :to="{ name: 'authors-item', params: { slug: part.slug } }">{{ part.title }}</RouterLink><template v-else>{{ part.title ?? part }}</template></template></p>
</template>
