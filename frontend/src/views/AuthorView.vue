<script setup>
// The page about someone who wrote or translated works, with those works below it.
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../lib/api.js'
import { store } from '../lib/store.js'
import { setTitle } from '../lib/title.js'
import { formatDate } from '../lib/format.js'
import { linkText } from '../lib/settings.js'
import { renderArticle } from '../lib/markdown.js'
import AppIcon from '../components/AppIcon.vue'
import ArticleBody from '../components/ArticleBody.vue'
import LoadError from '../components/LoadError.vue'
import ReadingPage from '../components/ReadingPage.vue'
import WorkList from '../components/WorkList.vue'

const route = useRoute()
const author = ref(null)
const error = ref(null)

let seq = 0
async function load() {
  const mine = ++seq
  error.value = null
  author.value = null
  try {
    const found = await api.get(`/authors/${encodeURIComponent(route.params.slug)}`)
    if (mine !== seq) return
    author.value = found
    setTitle(found.title, 'Works')
    await nextTick()
    if (route.hash) document.getElementById(decodeURIComponent(route.hash.slice(1)))?.scrollIntoView()
  } catch (e) {
    if (mine !== seq) return
    error.value = e
    setTitle(e.status === 404 ? 'Author not found' : 'Error', 'Works')
  }
}
watch(() => route.params.slug, () => { if (route.name === 'authors-item') load() }, { immediate: true })

const rendered = computed(() => author.value && renderArticle(author.value.body, {
  title: author.value.title,
  entryText: linkText(author.value.linked_words),
  pictures: Object.fromEntries(author.value.pictures.map((p) => [p.id, p])),
}))
// (their own work that they also translated is among the works only)
const groups = computed(() => {
  const works = author.value?.works || []
  const wrote = (w) => w.author?.slug === author.value.slug
  return [
    { id: 'works', text: 'Works', works: works.filter(wrote) },
    { id: 'translations', text: 'Translations', works: works.filter((w) => !wrote(w)) },
  ].filter((g) => g.works.length)
})
const toc = computed(() => [
  ...(rendered.value?.toc || []), ...groups.value.map(({ id, text }) => ({ id, text, depth: 1, number: '' })),
])
</script>

<template>
  <!-- (the works alone need no contents) -->
  <ReadingPage :toc="rendered?.toc.length ? toc : []">
    <template v-if="error">
      <p class="crumb"><RouterLink :to="{ name: 'works' }">Works</RouterLink> / <RouterLink :to="{ name: 'authors' }">Authors</RouterLink></p>
      <LoadError :error="error" @retry="load" />
    </template>
    <div v-else-if="!author" class="skeleton" style="--lines: 8" role="status" aria-label="Loading"></div>
    <template v-else>
      <div class="bar">
        <p class="crumb"><RouterLink :to="{ name: 'works' }">Works</RouterLink> / <RouterLink :to="{ name: 'authors' }">Authors</RouterLink></p>
        <RouterLink v-if="store.session.editor" :to="{ name: 'authors-edit', params: { slug: author.slug } }" class="btn btn-primary btn-sm">Edit&nbsp;<AppIcon name="Edit" /></RouterLink>
      </div>
      <h1 class="title">{{ author.title }}</h1>
      <p v-if="author.summary" class="summary">{{ author.summary }}</p>
      <ArticleBody v-if="author.body" :article="rendered" />
      <p v-else-if="!author.summary" class="gone">Nothing has been written about this author yet.</p>
      <section v-for="g in groups" :key="g.id" class="group" :aria-labelledby="g.id">
        <h2 :id="g.id">{{ g.text }}</h2>
        <WorkList :works="g.works" :author="author.slug" />
      </section>
      <footer class="meta">Last edited {{ formatDate(author.updated_at, 'long') }}</footer>
    </template>
  </ReadingPage>
</template>

<style scoped>
.group {
  clear: both;
  margin-top: 2.5rem;
}
h2 {
  scroll-margin-top: calc(var(--spacing-header) + 1rem + var(--contents-bar, 0rem));
  font-size: 1.5rem;
  font-weight: 600;
}
</style>
