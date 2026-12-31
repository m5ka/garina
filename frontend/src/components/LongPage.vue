<script setup>
// A page of the site written in Markdown (About, Grammar), with its contents beside it. What is in the
// slot follows the text; `more` are its headings, for the contents.
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../lib/api.js'
import { store } from '../lib/store.js'
import { setTitle } from '../lib/title.js'
import { formatDate } from '../lib/format.js'
import { linkText } from '../lib/settings.js'
import { renderArticle } from '../lib/markdown.js'
import AppIcon from './AppIcon.vue'
import ArticleBody from './ArticleBody.vue'
import LoadError from './LoadError.vue'
import ReadingPage from './ReadingPage.vue'

const props = defineProps({
  slug: { type: String, required: true },
  more: { type: Array, default: () => [] }, // [{ id, text, depth }]
})
const route = useRoute()
const page = ref(null)
const error = ref(null)

async function load() {
  error.value = null
  page.value = null
  try {
    page.value = await api.get(`/pages/${props.slug}`)
    setTitle(page.value.title)
    await nextTick()
    if (route.hash) document.getElementById(decodeURIComponent(route.hash.slice(1)))?.scrollIntoView()
  } catch (e) {
    error.value = e
  }
}
watch(() => props.slug, load, { immediate: true })

const rendered = computed(() => page.value && renderArticle(page.value.body, {
  title: page.value.title,
  entryText: linkText(page.value.linked_words),
  pictures: Object.fromEntries(page.value.pictures.map((p) => [p.id, p])),
}))
const toc = computed(() => {
  if (!rendered.value) return []
  let first = rendered.value.toc.filter((h) => h.depth === 1).length
  let second = 0
  return [...rendered.value.toc, ...props.more.map((h) => {
    if (h.depth === 1) { first++; second = 0 } else second++
    return { ...h, number: h.depth === 1 ? `${first}` : `${first}.${second}` }
  })]
})
</script>

<template>
  <ReadingPage :toc="toc">
    <LoadError v-if="error" :error="error" @retry="load" />
    <div v-else-if="!page" class="skeleton" style="--lines: 12" role="status" aria-label="Loading"></div>
    <template v-else>
      <div class="bar">
        <h1 class="title">{{ page.title }}</h1>
        <RouterLink v-if="store.session.editor" :to="{ name: `${slug}-edit` }" class="btn btn-primary btn-sm">Edit&nbsp;<AppIcon name="Edit" /></RouterLink>
      </div>
      <p v-if="page.summary" class="summary">{{ page.summary }}</p>
      <ArticleBody v-if="page.body" :article="rendered" />
      <p v-else class="gone">Nothing has been written here yet.</p>
      <slot />
      <footer v-if="page.updated_at" class="meta">Last edited {{ formatDate(page.updated_at, 'long') }}</footer>
    </template>
  </ReadingPage>
</template>
