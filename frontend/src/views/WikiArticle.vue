<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../lib/api.js'
import { store, tagById, toast } from '../lib/store.js'
import { setTitle } from '../lib/title.js'
import { formatDate } from '../lib/format.js'
import { linkText } from '../lib/settings.js'
import { renderArticle } from '../lib/markdown.js'
import ArticleBody from '../components/ArticleBody.vue'
import CdsIcon from '../components/CdsIcon.vue'
import EntryLinkChip from '../components/EntryLinkChip.vue'

const route = useRoute()
const router = useRouter()
const article = ref(null)
const error = ref('')
const missing = ref(false)
const revisions = ref(null)

let seq = 0
async function load() {
  const mine = ++seq
  const slug = String(route.params.slug)
  error.value = ''
  missing.value = false
  revisions.value = null
  try {
    const found = await api.get(`/wiki/articles/${encodeURIComponent(slug)}`)
    if (mine !== seq) return
    article.value = found
    setTitle(found.title, 'Wiki')
    // an address it used to have: show the one it has now
    if (found.slug !== slug) router.replace({ name: 'wiki-article', params: { slug: found.slug }, hash: route.hash })
    await nextTick()
    if (route.hash) document.getElementById(decodeURIComponent(route.hash.slice(1)))?.scrollIntoView()
  } catch (e) {
    if (mine !== seq) return
    article.value = null
    missing.value = e.status === 404
    error.value = missing.value ? 'There is no article here.' : e.message
    setTitle(missing.value ? 'Article not found' : 'Error', 'Wiki')
  }
}
watch(() => route.params.slug, (slug) => {
  if (route.name === 'wiki-article' && slug !== article.value?.slug) load()
}, { immediate: true })

const rendered = computed(() => renderArticle(article.value.body, {
  title: article.value.title,
  entryText: linkText(article.value.linked_words),
  pictures: Object.fromEntries(article.value.pictures.map((p) => [p.id, p])),
}))
const hasContents = computed(() => rendered.value.toc.length > 1)
// open beside the text; on narrow screens it stands above it, closed
const contentsOpen = window.matchMedia('(min-width: 66rem)').matches
const tags = computed(() => article.value.tags.map(tagById).filter(Boolean).sort((a, b) => a.name.localeCompare(b.name)))
const edited = computed(() => formatDate(article.value.updated_at, 'long'))
const DID = { created: 'added', updated: 'edited' }

async function random() {
  const { slug } = await api.get('/wiki/random', { exclude: article.value.slug })
  router.push({ name: 'wiki-article', params: { slug } })
}
async function loadRevisions() {
  try {
    revisions.value = await api.get(`/wiki/articles/${article.value.slug}/revisions`)
  } catch (e) {
    toast('Could not load the history', { kind: 'error', subtitle: e.message })
  }
}
</script>

<template>
  <div class="page" :class="{ 'with-contents': article && hasContents }">
    <template v-if="error">
      <p class="crumb"><RouterLink :to="{ name: 'wiki' }">Wiki</RouterLink></p>
      <p class="gone">{{ error }}</p>
      <RouterLink v-if="missing && store.session.editor" :to="{ name: 'wiki-new', query: { title: String(route.params.slug).replace(/-/g, ' ') } }" class="cds--btn cds--btn--primary cds--btn--md">Write it&nbsp;<CdsIcon name="Edit" /></RouterLink>
    </template>
    <cds-skeleton-text v-else-if="!article" paragraph lines="8"></cds-skeleton-text>
    <template v-else>
      <nav v-if="hasContents" class="contents" aria-label="Contents">
        <details :open="contentsOpen">
          <summary>Contents</summary>
          <ol>
            <li v-for="h in rendered.toc" :key="h.id" :style="{ '--depth': h.depth - 1 }">
              <RouterLink :to="{ hash: `#${h.id}` }"><span class="number">{{ h.number }}</span>{{ ' ' + h.text }}</RouterLink>
            </li>
          </ol>
        </details>
      </nav>
      <article>
        <div class="bar">
          <p class="crumb"><RouterLink :to="{ name: 'wiki' }">Wiki</RouterLink><template v-if="tags.length"> / <RouterLink :to="{ name: 'wiki-category', params: { name: tags[0].name } }">{{ tags[0].name }}</RouterLink></template></p>
          <div class="button-row">
            <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm" @click="random">Random article</button>
            <RouterLink v-if="store.session.editor" :to="{ name: 'wiki-edit', params: { slug: article.slug } }" class="cds--btn cds--btn--primary cds--btn--sm">Edit&nbsp;<CdsIcon name="Edit" /></RouterLink>
          </div>
        </div>
        <h1 class="title">{{ article.title }}</h1>
        <ArticleBody v-if="article.body" :article="rendered" />
        <p v-else class="gone">Nothing has been written here yet.</p>

        <section v-if="article.entries.length" class="block">
          <h2>In the dictionary</h2>
          <div class="chips"><EntryLinkChip v-for="e in article.entries" :key="e.id" :link="e" /></div>
        </section>
        <section v-if="tags.length" class="block categories">
          <h2>{{ tags.length === 1 ? 'Category' : 'Categories' }}</h2>
          <RouterLink v-for="t in tags" :key="t.id" :to="{ name: 'wiki-category', params: { name: t.name } }">{{ t.emoji }} {{ t.name }}</RouterLink>
        </section>
        <footer class="meta">
          <span>Last edited {{ edited }}</span>
          <button v-if="store.session.editor && !revisions" type="button" class="linklike" @click="loadRevisions">history</button>
        </footer>
        <ul v-if="revisions" class="meta-list">
          <li v-for="r in revisions" :key="r.id">{{ formatDate(r.created_at) }} {{ new Date(r.created_at).toLocaleTimeString('en-GB', { timeStyle: 'short' }) }}: {{ DID[r.action] || r.action }} by {{ r.user || 'unknown' }}</li>
        </ul>
      </article>
    </template>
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
  color: var(--cds-text-secondary);
}
.title {
  margin: 0.5rem 0 1.25rem;
  font-family: var(--garina-serif);
  font-size: 2.625rem;
  font-weight: 600;
  line-height: 1.2;
  overflow-wrap: anywhere;
}
.gone {
  margin: 1rem 0;
  color: var(--cds-text-secondary);
}
.contents {
  margin-bottom: 1.5rem;
  font-size: 0.875rem;
}
.contents summary {
  padding: 0.5rem 0;
  font-weight: 600;
  cursor: pointer;
}
.contents ol {
  margin: 0;
  padding: 0;
  list-style: none;
}
.contents li {
  padding: 0.25rem 0 0.25rem calc(var(--depth) * 1rem);
  line-height: 1.35;
}
.contents a {
  text-decoration: none;
}
.contents a:hover {
  text-decoration: underline;
}
.number {
  margin-right: 0.25rem;
  color: var(--cds-text-helper);
}
@media (min-width: 66rem) {
  .page.with-contents {
    display: grid;
    grid-template-columns: 14rem minmax(0, 1fr);
    gap: 3rem;
    max-width: 67rem;
  }
  .contents {
    position: sticky;
    top: calc(var(--garina-header-height) + 1.5rem);
    align-self: start;
    max-height: calc(100dvh - var(--garina-header-height) - 3rem);
    overflow-y: auto;
  }
}
.block {
  clear: both;
  margin-top: 2.5rem;
}
.block h2 {
  margin-bottom: 0.5rem;
  font-size: 0.75rem;
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--cds-text-secondary);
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
  padding: 0.625rem 0.75rem;
  background: var(--cds-layer-01);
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
  display: flex;
  gap: 1rem;
  margin-top: 1rem;
  font-size: 0.75rem;
  color: var(--cds-text-helper);
}
.meta-list {
  margin-top: 0.5rem;
  font-size: 0.75rem;
  color: var(--cds-text-secondary);
}
.linklike {
  padding: 0;
  border: 0;
  background: none;
  color: var(--cds-link-primary);
  font: inherit;
  text-decoration: underline;
  cursor: pointer;
}
</style>
