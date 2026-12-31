<script setup>
// A work: its text, its PDF, or both, after what its preface says about it.
import { computed, defineAsyncComponent, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../lib/api.js'
import { store } from '../lib/store.js'
import { setTitle } from '../lib/title.js'
import { formatDate } from '../lib/format.js'
import { linkText } from '../lib/settings.js'
import { renderArticle } from '../lib/markdown.js'
import { KINDS, fileSize } from '../lib/works.js'
import AppIcon from '../components/AppIcon.vue'
import ArticleBody from '../components/ArticleBody.vue'
import LoadError from '../components/LoadError.vue'
import ReadingPage from '../components/ReadingPage.vue'
import WorkByline from '../components/WorkByline.vue'
import WorkPreface from '../components/WorkPreface.vue'

const PdfReader = defineAsyncComponent(() => import('../components/PdfReader.vue'))
const route = useRoute()
const work = ref(null)
const error = ref(null)

let seq = 0
async function load() {
  const mine = ++seq
  error.value = null
  work.value = null
  try {
    const found = await api.get(`/works/${encodeURIComponent(route.params.slug)}`)
    if (mine !== seq) return
    work.value = found
    setTitle(found.title, 'Works')
    await nextTick()
    if (route.hash) document.getElementById(decodeURIComponent(route.hash.slice(1)))?.scrollIntoView()
  } catch (e) {
    if (mine !== seq) return
    error.value = e
    setTitle(e.status === 404 ? 'Work not found' : 'Error', 'Works')
  }
}
watch(() => route.params.slug, () => { if (route.name === 'works-item') load() }, { immediate: true })

const render = (text, options) => renderArticle(text, {
  title: work.value.title,
  entryText: linkText(work.value.linked_words),
  pictures: Object.fromEntries(work.value.pictures.map((p) => [p.id, p])),
  ...options,
})
const rendered = computed(() => work.value && render(work.value.body))
const preface = computed(() => work.value?.preface && render(work.value.preface, { idPrefix: 'p-' }))
const toc = computed(() => [
  ...(preface.value ? [{ id: 'preface', text: 'Preface', depth: 1, number: '' }] : []), ...(rendered.value?.toc || []),
])
const kind = computed(() => KINDS.find((k) => k.value === work.value.kind))
</script>

<template>
  <ReadingPage :toc="toc">
    <template v-if="error">
      <p class="crumb"><RouterLink :to="{ name: 'works' }">Works</RouterLink></p>
      <LoadError :error="error" @retry="load" />
    </template>
    <div v-else-if="!work" class="skeleton" style="--lines: 8" role="status" aria-label="Loading"></div>
    <template v-else>
      <div class="bar">
        <p class="crumb"><RouterLink :to="{ name: 'works' }">Works</RouterLink><template v-if="work.medium"> / <RouterLink :to="{ name: 'works', query: { type: work.medium } }">{{ work.medium }}</RouterLink></template></p>
        <RouterLink v-if="store.session.editor" :to="{ name: 'works-edit', params: { slug: work.slug } }" class="btn btn-primary btn-sm">Edit&nbsp;<AppIcon name="Edit" /></RouterLink>
      </div>
      <h1 class="title work-title">{{ work.title }}</h1>
      <WorkByline :work="work" class="byline" />
      <p class="kind">
        <span class="chip">{{ kind.label }}</span>
        <span v-if="work.status === 'in_progress'" class="chip progress"><AppIcon name="Edit" :size="12" /> In progress</span>
      </p>
      <p v-if="work.summary" class="summary">{{ work.summary }}</p>
      <p v-if="work.document" class="button-row files">
        <a :href="work.document.url" target="_blank" class="btn btn-outline">Open the PDF&nbsp;<AppIcon name="Launch" /></a>
        <a :href="work.document.url" :download="`${work.slug}.pdf`" class="btn btn-secondary">Download ({{ fileSize(work.document.size) }})&nbsp;<AppIcon name="Download" /></a>
      </p>
      <WorkPreface v-if="preface" :article="preface" />
      <ArticleBody v-if="work.body" :article="rendered" lookup />
      <PdfReader v-if="work.document" :key="work.document.url" class="pdf" :url="work.document.url" :title="work.title" />
      <p v-if="!work.body && !work.document" class="gone">There is nothing to read here yet.</p>
      <footer class="meta">Last edited {{ formatDate(work.updated_at, 'long') }}</footer>
    </template>
  </ReadingPage>
</template>

<style scoped>
.reading-page .work-title {
  margin-bottom: 0.25rem;
}
.byline {
  font-size: 1.125rem;
}
.kind {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin: 0.75rem 0 1.5rem;
}
.progress {
  background: color-mix(in oklab, var(--color-warning) 18%, var(--color-page));
}
.reading-page .summary {
  margin-top: 0;
}
.files {
  margin-bottom: 1.75rem;
}
.pdf {
  margin-top: 1.75rem;
}
/* without contents beside it, an open book may be wider than the text */
@media (min-width: 54rem) {
  .reading-page:not(.with-contents) .pdf {
    margin-inline: calc((100% - min(72rem, 100vw - 4rem)) / 2);
  }
}
</style>
