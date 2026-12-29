<script setup>
// The name of a variety (dialect) of Oderian, leading to the page about it.
defineProps({
  variety: { type: Object, required: true }, // { slug, name }
  title: { type: String, default: '' },
})
</script>

<template>
  <RouterLink class="variety-badge" :to="{ name: 'variety', params: { slug: variety.slug } }" :title="title || `About ${variety.name}`">{{ variety.name }}</RouterLink>
</template>

<style scoped>
.variety-badge {
  display: inline-block;
  padding: 0 0.625rem;
  border-radius: 0.75rem;
  background: var(--color-fill);
  color: var(--color-ink);
  font-size: 0.75rem;
  line-height: 1.5rem;
  text-decoration: none;
  overflow-wrap: anywhere;
}
.variety-badge:hover {
  background: var(--color-fill-strong);
  text-decoration: underline;
}
</style>
