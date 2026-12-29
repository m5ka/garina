<script setup>
// An icon of lib/icons.js. With a label it is announced; without, it is decoration.
import { icons } from '../lib/icons.js'

defineProps({ name: { type: String, required: true }, label: String, size: { type: Number, default: 16 } })
</script>

<template>
  <component
    :is="icons[name]"
    class="icon"
    :size="size"
    :stroke-width="1.75"
    :role="label ? 'img' : undefined"
    :aria-label="label"
    :aria-hidden="label ? undefined : 'true'"
  />
</template>

<style scoped>
.icon {
  display: inline-block; /* some stand in running text */
  flex: none;
}
</style>
