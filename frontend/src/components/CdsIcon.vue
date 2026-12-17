<script setup>
import { computed } from 'vue'
import { icons } from '../lib/icons.js'

const props = defineProps({ name: { type: String, required: true }, label: String })
const icon = computed(() => icons[props.name])

function render(node) {
  return node.content?.map((c) => `<${c.elem} ${Object.entries(c.attrs).map(([k, v]) => `${k}="${v}"`).join(' ')}/>`).join('') ?? ''
}
</script>

<template>
  <svg
    v-if="icon"
    xmlns="http://www.w3.org/2000/svg"
    :viewBox="icon.attrs.viewBox"
    :width="icon.attrs.width"
    :height="icon.attrs.height"
    fill="currentColor"
    :aria-hidden="label ? undefined : 'true'"
    :aria-label="label"
    :role="label ? 'img' : undefined"
    focusable="false"
    v-html="render(icon)"
  />
</template>
