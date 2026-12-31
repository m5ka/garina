<script setup>
// Everyone who wrote or translated a work.
import { onMounted, ref } from 'vue'
import { api } from '../lib/api.js'
import { store } from '../lib/store.js'
import { setTitle } from '../lib/title.js'
import AppIcon from '../components/AppIcon.vue'
import LoadError from '../components/LoadError.vue'

const authors = ref(null)
const error = ref(null)
async function load() {
  error.value = null
  setTitle('Authors', 'Works')
  try {
    authors.value = await api.get('/authors')
  } catch (e) {
    error.value = e
  }
}
onMounted(load)
</script>

<template>
  <div class="page">
    <p class="crumb"><RouterLink :to="{ name: 'works' }">Works</RouterLink></p>
    <header class="head">
      <div>
        <h1 class="title">Authors</h1>
        <p class="lead">Those who wrote or translated the works.</p>
      </div>
      <RouterLink v-if="store.session.editor" :to="{ name: 'authors-new' }" class="btn btn-primary">New author&nbsp;<AppIcon name="Add" /></RouterLink>
    </header>

    <LoadError v-if="error" :error="error" @retry="load" />
    <div v-else-if="!authors" class="skeleton" style="--lines: 6" role="status" aria-label="Loading"></div>
    <p v-else-if="!authors.length" class="quiet">There are no authors yet.</p>
    <ul v-else>
      <li v-for="a in authors" :key="a.slug">
        <h2><RouterLink :to="{ name: 'authors-item', params: { slug: a.slug } }">{{ a.title }}</RouterLink></h2>
        <p v-if="a.summary" class="quiet">{{ a.summary }}</p>
        <p class="count">{{ a.work_count }} {{ a.work_count === 1 ? 'work' : 'works' }}</p>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.page {
  max-width: 50rem;
  margin: 0 auto;
  padding: 1.5rem 1.5rem 4rem;
}
.crumb {
  font-size: 0.875rem;
}
.head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1rem;
  margin: 0.5rem 0 1rem;
}
.title {
  font-size: 2.25rem;
  font-weight: 700;
  line-height: 1.2;
}
.lead {
  margin-top: 0.25rem;
  font-size: 1.125rem;
  color: var(--color-ink-soft);
}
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
h2 {
  font-size: 1.25rem;
  font-weight: 700;
  line-height: 1.3;
  overflow-wrap: anywhere;
}
h2 a {
  text-decoration: none;
}
h2 a:hover {
  text-decoration: underline;
}
.quiet {
  margin-top: 0.25rem;
  color: var(--color-ink-soft);
}
.count {
  margin-top: 0.25rem;
  font-size: 0.8125rem;
  color: var(--color-ink-soft);
}
</style>
