<script setup>
// Works one below the other: what each is, and a link to it.
import AppIcon from './AppIcon.vue'
import WorkByline from './WorkByline.vue'

defineProps({
  works: { type: Array, required: true },
  author: { type: String, default: '' }, // the address of the author whose page this is on
})
</script>

<template>
  <ul>
    <li v-for="w in works" :key="w.slug">
      <h3><RouterLink :to="{ name: 'works-item', params: { slug: w.slug } }">{{ w.title }}</RouterLink></h3>
      <WorkByline :work="w" :here="author" />
      <p v-if="w.summary" class="intro">{{ w.summary }}</p>
      <p class="about">
        <span v-if="w.medium">{{ w.medium }}</span>
        <span v-if="w.has_document"><AppIcon name="Document" :size="12" /> PDF</span>
        <span v-if="w.status === 'in_progress'" class="progress"><AppIcon name="Edit" :size="12" /> In progress</span>
      </p>
    </li>
  </ul>
</template>

<style scoped>
ul {
  margin: 0;
  padding: 0;
  list-style: none;
}
li {
  padding: 0.875rem 0;
  border-bottom: 1px solid var(--color-line);
}
li:last-child {
  border-bottom: 0;
}
h3 {
  font-size: 1.25rem;
  font-weight: 700;
  line-height: 1.3;
}
h3 a {
  text-decoration: none;
}
h3 a:hover {
  text-decoration: underline;
}
.intro {
  margin-top: 0.25rem;
  color: var(--color-ink-soft);
}
.about {
  display: flex;
  flex-wrap: wrap;
  gap: 0.125rem 1rem;
  margin-top: 0.375rem;
  font-size: 0.8125rem;
  color: var(--color-ink-soft);
}
.about span {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
}
.progress {
  font-style: italic;
}
</style>
