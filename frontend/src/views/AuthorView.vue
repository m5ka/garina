<script setup>
// The page about someone who wrote or translated works, with those works below it. Who has an article on
// Culture is introduced with the start of that.
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../lib/api.js'
import { store } from '../lib/store.js'
import { setTitle } from '../lib/title.js'
import { articleRoute } from '../lib/sections.js'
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
      <section v-if="author.article" class="about" aria-labelledby="about">
        <h2 id="about"><AppIcon name="Amphora" />From Culture</h2>
        <img v-if="author.article.thumbnail" class="thumbnail" :src="author.article.thumbnail.url" :width="author.article.thumbnail.width" :height="author.article.thumbnail.height" alt="" />
        <p v-for="(p, i) in author.article.opening" :key="i">{{ p }}</p>
        <RouterLink :to="articleRoute(author.article)">{{ author.article.opening.length ? 'Continue reading' : `Read about ${author.title}` }} in Culture</RouterLink>
      </section>
      <ArticleBody v-else-if="author.body" :article="rendered" />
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
/* set apart like a work's preface (WorkPreface.vue): it is from another section */
.about {
  display: flow-root;
  padding: 1.25rem 1.5rem 1.5rem;
  border-radius: var(--radius-panel);
  background: var(--color-surface);
  line-height: 1.6;
  overflow-wrap: anywhere;
}
.about h2 {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin-bottom: 0.5rem;
  font-size: 1rem;
  font-weight: 700;
  color: var(--color-ink-soft);
}
.about p {
  margin-bottom: 0.75rem;
}
.thumbnail {
  float: right;
  width: clamp(6rem, 30%, 11rem);
  height: auto;
  max-height: 14rem;
  margin: 0.25rem 0 0.75rem 1.25rem;
  border-radius: 1rem;
  object-fit: cover;
}
</style>
