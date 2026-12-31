<script setup>
// All articles of a section by title, those in one category, or a search (?q=…).
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError, api } from '../lib/api.js'
import { store } from '../lib/store.js'
import { SECTIONS } from '../lib/sections.js'
import { setTitle } from '../lib/title.js'
import ArticleList from '../components/ArticleList.vue'
import LoadError from '../components/LoadError.vue'

const route = useRoute()
const router = useRouter()
const section = SECTIONS[route.meta.section] // (another section gets another instance: see App.vue)
const PAGE = 50

const items = ref([])
const count = ref(null)
const error = ref(null)
const q = ref(String(route.query.q || ''))

const name = computed(() => (route.name === `${section.key}-category` ? String(route.params.name) : ''))
const tag = computed(() => (name.value ? store.meta.tags.find((t) => t.name === name.value) : null))
const heading = computed(() => (name.value ? `${tag.value?.emoji || ''} ${name.value}`.trim() : 'All articles'))

let seq = 0
async function load(more = false) {
  const mine = ++seq
  error.value = null
  if (name.value && !tag.value) {
    items.value = []
    count.value = null
    error.value = new ApiError(404, 'There is no such category.')
    return
  }
  try {
    const page = await api.get(`/${section.key}/articles`, {
      q: route.query.q, category: tag.value?.id, offset: more ? items.value.length : 0, limit: PAGE,
    })
    if (mine !== seq) return
    items.value = more ? items.value.concat(page.items) : page.items
    count.value = page.count
  } catch (e) {
    if (mine === seq) error.value = e
  }
}
watch(() => [route.name, route.params.name, route.query.q], () => {
  if (!String(route.name).startsWith(`${section.key}-`)) return // on the way to another page
  if ((route.query.q || '') !== q.value.trim()) q.value = String(route.query.q || '')
  setTitle(name.value || 'All articles', section.name)
  load()
}, { immediate: true })

let debounce
watch(q, (text) => {
  clearTimeout(debounce)
  debounce = setTimeout(() => {
    if (route.name !== `${section.key}-all` && route.name !== `${section.key}-category`) return
    if (text.trim() !== (route.query.q || '')) router.replace({ query: text.trim() ? { q: text.trim() } : {} })
  }, 220)
})
</script>

<template>
  <div class="page">
    <p class="crumb"><RouterLink :to="{ name: section.key }">{{ section.name }}</RouterLink> / {{ name ? 'Category' : 'Articles' }}</p>
    <h1 class="title">{{ heading }}</h1>
    <p v-if="tag?.gloss_count" class="words">
      <RouterLink :to="{ name: 'lexicon', query: { tag: tag.id } }">Words on this topic in the dictionary →</RouterLink>
    </p>
    <input v-if="!name || tag" v-model="q" class="input" :aria-label="`Search ${name || section.inText}`" :placeholder="name ? 'Search this category…' : 'Search titles and text…'" autocomplete="off" spellcheck="false" />
    <LoadError v-if="error" :error="error" @retry="load()" />
    <template v-else-if="count !== null">
      <p class="quiet" aria-live="polite">{{ count ? `${count.toLocaleString('en-GB')} ${count === 1 ? 'article' : 'articles'}` : route.query.q ? 'No articles match.' : 'No articles yet.' }}</p>
      <ArticleList :articles="items" />
      <button v-if="items.length < count" type="button" class="btn" @click="load(true)">Show more</button>
    </template>
  </div>
</template>

<style scoped>
.page {
  max-width: 48rem;
  margin: 0 auto;
  padding: 2rem 1.5rem 4rem;
}
.crumb {
  font-size: 0.875rem;
  color: var(--color-ink-soft);
}
.title {
  margin: 0.25rem 0 1rem;
  font-size: 2.25rem;
  font-weight: 700;
  line-height: 1.2;
}
.words {
  margin-bottom: 1rem;
  font-size: 0.875rem;
}
.quiet {
  margin-top: 0.75rem;
  font-size: 0.875rem;
  color: var(--color-ink-soft);
}
</style>
