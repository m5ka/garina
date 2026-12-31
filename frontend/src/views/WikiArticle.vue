<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError, api } from '../lib/api.js'
import { store, tagById, toast } from '../lib/store.js'
import { SECTIONS, articleRoute } from '../lib/sections.js'
import { setTitle } from '../lib/title.js'
import { formatDate } from '../lib/format.js'
import { linkText } from '../lib/settings.js'
import { renderArticle } from '../lib/markdown.js'
import ArticleBody from '../components/ArticleBody.vue'
import AppIcon from '../components/AppIcon.vue'
import EntryLinkChip from '../components/EntryLinkChip.vue'
import LoadError from '../components/LoadError.vue'
import ReadingPage from '../components/ReadingPage.vue'

const route = useRoute()
const router = useRouter()
const section = SECTIONS[route.meta.section] // (another section gets another instance: see App.vue)
const article = ref(null)
const error = ref(null)
const missing = ref(false)
const revisions = ref(null)

let seq = 0
async function load() {
  const mine = ++seq
  const slug = String(route.params.slug)
  error.value = null
  missing.value = false
  revisions.value = null
  try {
    const found = await api.get(`/${section.key}/articles/${encodeURIComponent(slug)}`)
    if (mine !== seq) return
    article.value = found
    setTitle(found.title, section.name)
    // an address it used to have: show the one it has now
    if (found.slug !== slug) router.replace({ ...articleRoute(found), hash: route.hash })
    await nextTick()
    if (route.hash) document.getElementById(decodeURIComponent(route.hash.slice(1)))?.scrollIntoView()
  } catch (e) {
    if (mine !== seq) return
    article.value = null
    missing.value = e.status === 404
    error.value = missing.value ? new ApiError(404, 'There is no article here.') : e
    setTitle(missing.value ? 'Article not found' : 'Error', section.name)
  }
}
watch(() => route.params.slug, (slug) => {
  if (route.name === `${section.key}-article` && slug !== article.value?.slug) load()
}, { immediate: true })

const rendered = computed(() => renderArticle(article.value.body, {
  title: article.value.title,
  entryText: linkText(article.value.linked_words),
  pictures: Object.fromEntries(article.value.pictures.map((p) => [p.id, p])),
}))
const tags = computed(() => article.value.tags.map(tagById).filter(Boolean).sort((a, b) => a.name.localeCompare(b.name)))
const edited = computed(() => formatDate(article.value.updated_at, 'long'))
const DID = { created: 'added', updated: 'edited' }

async function loadRevisions() {
  try {
    revisions.value = await api.get(`/${section.key}/articles/${article.value.slug}/revisions`)
  } catch (e) {
    toast('Could not load the history', { kind: 'error', subtitle: e.message })
  }
}
</script>

<template>
  <ReadingPage :toc="article ? rendered.toc : []">
    <template v-if="error">
      <p class="crumb"><RouterLink :to="{ name: section.key }">{{ section.name }}</RouterLink></p>
      <LoadError :error="error" @retry="load" />
      <RouterLink v-if="missing && store.session.editor" :to="{ name: `${section.key}-new`, query: { title: String(route.params.slug).replace(/-/g, ' ') } }" class="btn btn-primary">Write it&nbsp;<AppIcon name="Edit" /></RouterLink>
    </template>
    <div v-else-if="!article" class="skeleton" style="--lines: 8" role="status" aria-label="Loading"></div>
    <template v-else>
      <div class="bar">
        <p class="crumb"><RouterLink :to="{ name: section.key }">{{ section.name }}</RouterLink><template v-if="tags.length"> / <RouterLink :to="{ name: `${section.key}-category`, params: { name: tags[0].name } }">{{ tags[0].name }}</RouterLink></template></p>
        <div class="button-row">
          <a v-if="article.wikipedia_url" :href="article.wikipedia_url" target="_blank" rel="noopener" hreflang="en" class="btn btn-sm" title="Read about this on the English Wikipedia (opens in a new tab)">Wikipedia&nbsp;<AppIcon name="Launch" /></a>
          <RouterLink v-if="store.session.editor" :to="{ name: `${section.key}-edit`, params: { slug: article.slug } }" class="btn btn-primary btn-sm">Edit&nbsp;<AppIcon name="Edit" /></RouterLink>
        </div>
      </div>
      <h1 class="title">{{ article.title }}</h1>
      <p v-if="article.translation" class="translation" lang="en">{{ article.translation }}</p>
      <ArticleBody v-if="article.body" :article="rendered" :lookup="section.oderian" />
      <p v-else class="gone">Nothing has been written here yet.</p>

      <section v-if="article.entries.length" class="part">
        <h2>In the dictionary</h2>
        <div class="chips"><EntryLinkChip v-for="e in article.entries" :key="e.id" :link="e" /></div>
      </section>
      <section v-if="tags.length" class="part categories">
        <h2>{{ tags.length === 1 ? 'Category' : 'Categories' }}</h2>
        <RouterLink v-for="t in tags" :key="t.id" :to="{ name: `${section.key}-category`, params: { name: t.name } }">{{ t.emoji }} {{ t.name }}</RouterLink>
      </section>
      <footer class="meta">
        <span>Last edited {{ edited }}</span>
        <button v-if="store.session.editor && !revisions" type="button" class="linklike" @click="loadRevisions">history</button>
      </footer>
      <ul v-if="revisions" class="meta-list">
        <li v-for="r in revisions" :key="r.id">{{ formatDate(r.created_at) }} {{ new Date(r.created_at).toLocaleTimeString('en-GB', { timeStyle: 'short' }) }}: {{ DID[r.action] || r.action }} by {{ r.user || 'unknown' }}</li>
      </ul>
    </template>
  </ReadingPage>
</template>

<style scoped>
.translation {
  margin: -0.75rem 0 1.5rem;
  font-size: 1.1875rem;
  color: var(--color-ink-soft);
  overflow-wrap: anywhere;
}
.part {
  clear: both;
  margin-top: 2.5rem;
}
.part h2 {
  margin-bottom: 0.5rem;
  font-size: 0.875rem;
  font-weight: 700;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}
.categories {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0.25rem 1rem;
  padding: 0.625rem 1.25rem;
  border-radius: var(--radius-control);
  background: var(--color-surface);
  font-size: 0.875rem;
}
.categories h2 {
  margin: 0;
}
.categories a {
  text-decoration: none;
}
.categories a:hover {
  text-decoration: underline;
}
.meta {
  margin-top: 1rem;
}
.meta-list {
  margin-top: 0.5rem;
  font-size: 0.75rem;
  color: var(--color-ink-soft);
}
.linklike {
  background: none;
  color: var(--color-link);
  text-decoration: underline;
  cursor: pointer;
}
</style>
