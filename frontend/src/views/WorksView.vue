<script setup>
// All works: translations into Oderian and original writing in it, by media type.
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../lib/api.js'
import { store } from '../lib/store.js'
import { KINDS } from '../lib/works.js'
import AppIcon from '../components/AppIcon.vue'
import LoadError from '../components/LoadError.vue'
import WorkList from '../components/WorkList.vue'

const route = useRoute()
const works = ref(null)
const error = ref(null)
async function load() {
  error.value = null
  try {
    works.value = await api.get('/works')
  } catch (e) {
    error.value = e
  }
}
onMounted(load)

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
        <p class="authors"><RouterLink :to="{ name: 'authors' }">Authors and translators</RouterLink></p>
      </div>
      <RouterLink v-if="store.session.editor" :to="{ name: 'works-new' }" class="btn btn-primary">New work&nbsp;<AppIcon name="Add" /></RouterLink>
    </header>

    <LoadError v-if="error" :error="error" @retry="load" />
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
        <WorkList :works="g.works" />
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
.authors {
  margin-top: 0.5rem;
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
.quiet {
  margin-top: 1rem;
  color: var(--color-ink-soft);
}
</style>
