<script setup>
// All works: translations into Oderian and original writing in it, by media type.
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../lib/api.js'
import { store } from '../lib/store.js'
import { KINDS, byline } from '../lib/works.js'
import AppIcon from '../components/AppIcon.vue'

const route = useRoute()
const works = ref(null)
const error = ref('')
onMounted(async () => {
  try {
    works.value = await api.get('/works')
  } catch (e) {
    error.value = e.message
  }
})

const medium = computed(() => String(route.query.type || ''))
const media = computed(() => {
  const counts = new Map()
  for (const w of works.value || []) if (w.medium) counts.set(w.medium, (counts.get(w.medium) || 0) + 1)
  return [...counts].map(([name, count]) => ({ name, count })).sort((a, b) => a.name.localeCompare(b.name))
})
const groups = computed(() => KINDS.map((k) => ({
  ...k, works: (works.value || []).filter((w) => w.kind === k.value && (!medium.value || w.medium === medium.value)),
})).filter((k) => k.works.length))
</script>

<template>
  <div class="page">
    <header class="head">
      <div>
        <h1 class="title">Works</h1>
        <p class="lead">Translations into Oderian, and stories, poems and other writing in it.</p>
      </div>
      <RouterLink v-if="store.session.editor" :to="{ name: 'works-new' }" class="btn btn-primary">New work&nbsp;<AppIcon name="Add" /></RouterLink>
    </header>

    <p v-if="error" class="quiet">{{ error }}</p>
    <div v-else-if="!works" class="skeleton" style="--lines: 6" role="status" aria-label="Loading"></div>
    <p v-else-if="!works.length" class="quiet">There are no works yet.</p>
    <template v-else>
      <nav v-if="media.length > 1 || medium" class="media" aria-label="Media types">
        <RouterLink :to="{ query: {} }" class="chip" :class="{ on: !medium }" :aria-current="!medium ? 'true' : null">All</RouterLink>
        <RouterLink v-for="m in media" :key="m.name" :to="{ query: { type: m.name } }" class="chip" :class="{ on: medium === m.name }" :aria-current="medium === m.name ? 'true' : null">{{ m.name }} <span class="n">{{ m.count }}</span></RouterLink>
      </nav>
      <p v-if="!groups.length" class="quiet">There are no works of this type.</p>
      <section v-for="g in groups" :key="g.value">
        <h2>{{ g.plural }}</h2>
        <ul>
          <li v-for="w in g.works" :key="w.slug">
            <h3><RouterLink :to="{ name: 'works-item', params: { slug: w.slug } }">{{ w.title }}</RouterLink></h3>
            <p v-if="byline(w)">{{ byline(w) }}</p>
            <p v-if="w.summary" class="summary">{{ w.summary }}</p>
            <p class="about">
              <span v-if="w.medium">{{ w.medium }}</span>
              <span v-if="w.has_document"><AppIcon name="Document" :size="12" /> PDF</span>
              <span v-if="w.status === 'in_progress'" class="progress"><AppIcon name="Edit" :size="12" /> In progress</span>
            </p>
          </li>
        </ul>
      </section>
    </template>
  </div>
</template>

<style scoped>
.page {
  max-width: 50rem;
  margin: 0 auto;
  padding: 2.5rem 1.5rem 4rem;
}
.head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1rem;
  margin-bottom: 1.5rem;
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
.media {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}
.media .chip {
  min-height: 2rem;
  padding: 0 0.875rem;
  text-decoration: none;
}
.media .on {
  background: var(--color-accent);
  color: var(--color-on-accent);
}
.n {
  opacity: 0.7;
}
section {
  margin-top: 2.5rem;
}
h2 {
  font-size: 1.5rem;
  font-weight: 600;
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
.summary {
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
.quiet {
  margin-top: 1rem;
  color: var(--color-ink-soft);
}
</style>
