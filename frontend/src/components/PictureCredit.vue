<script setup>
// A picture's credit on one line: “Photo: Jane Doe · CC BY-SA 3.0 · Wikimedia Commons”, the
// licence and the source linked. Flags a picture without a licence (for editors).
import { computed } from 'vue'
import { safeUrl } from '../lib/wiktionary.js'
import { sourceName } from '../lib/pictures.js'

const props = defineProps({ picture: { type: Object, required: true }, warn: Boolean })
const licenceUrl = computed(() => safeUrl(props.picture.licence_url))
const sourceUrl = computed(() => safeUrl(props.picture.source_url))
const source = computed(() => sourceName(props.picture.source_url))
</script>

<template>
  <span class="credit">
    <span v-if="picture.author">{{ picture.author }}</span>
    <template v-if="picture.licence">
      <span v-if="picture.author" class="sep" aria-hidden="true"> · </span>
      <a v-if="licenceUrl" :href="licenceUrl" target="_blank" rel="noopener noreferrer nofollow license">{{ picture.licence }}</a>
      <span v-else>{{ picture.licence }}</span>
    </template>
    <template v-if="sourceUrl">
      <span v-if="picture.author || picture.licence" class="sep" aria-hidden="true"> · </span>
      <a :href="sourceUrl" target="_blank" rel="noopener noreferrer nofollow">{{ source || 'source' }}</a>
    </template>
    <span v-if="warn && !picture.licence" class="no-licence">no licence given</span>
  </span>
</template>

<style scoped>
.credit a {
  color: inherit;
  text-decoration: underline;
  text-decoration-color: color-mix(in srgb, currentColor 45%, transparent);
  text-underline-offset: 2px;
}
.credit a:hover {
  text-decoration-color: currentColor;
}
.no-licence {
  margin-left: 0.35rem;
  color: var(--cds-text-error);
}
</style>
