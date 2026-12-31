<script setup>
// The page about a variety (dialect) of Oderian; its words are in the word list, which can be shown in it.
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../lib/api.js'
import { store } from '../lib/store.js'
import { setTitle } from '../lib/title.js'
import { linkText } from '../lib/settings.js'
import { renderArticle } from '../lib/markdown.js'
import ArticleBody from '../components/ArticleBody.vue'
import AppIcon from '../components/AppIcon.vue'
import LoadError from '../components/LoadError.vue'

const route = useRoute()
const variety = ref(null)
const error = ref(null)

let seq = 0
async function load() {
  const mine = ++seq
  error.value = null
  variety.value = null
  try {
    const found = await api.get(`/varieties/${encodeURIComponent(route.params.slug)}`)
    if (mine !== seq) return
    variety.value = found
    setTitle(found.name)
  } catch (e) {
    if (mine !== seq) return
    error.value = e
    setTitle(e.status === 404 ? 'Variety not found' : 'Error')
  }
}
watch(() => route.params.slug, () => { if (route.name === 'variety') load() }, { immediate: true })

const rendered = computed(() => renderArticle(variety.value.body, {
  title: variety.value.name,
  entryText: linkText(variety.value.linked_words),
  pictures: Object.fromEntries(variety.value.pictures.map((p) => [p.id, p])),
}))
</script>

<template>
  <div class="page">
    <template v-if="error">
      <p class="crumb"><RouterLink :to="{ name: 'about' }">About</RouterLink></p>
      <LoadError :error="error" @retry="load" />
    </template>
    <div v-else-if="!variety" class="skeleton" style="--lines: 8" role="status" aria-label="Loading"></div>
    <article v-else>
      <div class="bar">
        <p class="crumb"><RouterLink :to="{ name: 'about' }">About</RouterLink> / Varieties</p>
        <RouterLink v-if="store.session.editor" :to="{ name: 'variety-edit', params: { slug: variety.slug } }" class="btn btn-primary btn-sm">Edit&nbsp;<AppIcon name="Edit" /></RouterLink>
      </div>
      <h1 class="title">{{ variety.name }}</h1>
      <ArticleBody v-if="variety.body" :article="rendered" />
      <p v-else class="gone">Nothing has been written about this variety yet.</p>

      <p v-if="variety.entry_count" class="words">
        <RouterLink :to="{ name: 'lexicon', query: { variety: variety.slug, variety_only: '1' } }">Words in this variety in the dictionary →</RouterLink>
      </p>
    </article>
  </div>
</template>

<style scoped>
.page {
  max-width: 50rem;
  margin: 0 auto;
  padding: 1.5rem 1.5rem 4rem;
}
.bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}
.crumb {
  font-size: 0.875rem;
  color: var(--color-ink-soft);
}
.title {
  margin: 0.5rem 0 1.25rem;
  font-size: 2.25rem;
  font-weight: 700;
  line-height: 1.2;
  overflow-wrap: anywhere;
}
.gone {
  margin: 1rem 0;
  color: var(--color-ink-soft);
}
.words {
  clear: both;
  margin-top: 2rem;
}
</style>
