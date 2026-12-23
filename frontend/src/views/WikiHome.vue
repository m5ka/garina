<script setup>
// The wiki's front page: how many articles, a random one, the categories, the newest articles
// and, more quietly, what was changed lately.
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../lib/api.js'
import { store, tagById, toast } from '../lib/store.js'
import { formatDate } from '../lib/format.js'
import ArticleList from '../components/ArticleList.vue'
import CdsIcon from '../components/CdsIcon.vue'

const router = useRouter()
const home = ref(null)
const error = ref('')
const q = ref('')

async function load() {
  error.value = ''
  try {
    home.value = await api.get('/wiki/home')
  } catch (e) {
    error.value = e.message
  }
}
onMounted(load)
watch(() => store.session.editor, load)

const categories = computed(() => (home.value?.categories || [])
  .map((c) => ({ ...c, tag: tagById(c.id) })).filter((c) => c.tag)
  .sort((a, b) => a.tag.name.localeCompare(b.tag.name)))
const DID = { created: 'added', updated: 'edited', deleted: 'deleted' }

async function random() {
  try {
    const { slug } = await api.get('/wiki/random')
    router.push({ name: 'wiki-article', params: { slug } })
  } catch (e) {
    toast('No random article', { kind: 'error', subtitle: e.message })
  }
}
function search() {
  router.push({ name: 'wiki-all', query: q.value.trim() ? { q: q.value.trim() } : {} })
}
</script>

<template>
  <div class="page">
    <header class="head">
      <div>
        <h1 class="title">Wiki</h1>
        <p v-if="home" class="lead">
          <RouterLink :to="{ name: 'wiki-all' }"><strong>{{ home.count.toLocaleString('en-GB') }}</strong> {{ home.count === 1 ? 'article' : 'articles' }}</RouterLink>
        </p>
      </div>
      <div class="button-row">
        <RouterLink v-if="store.session.editor" :to="{ name: 'wiki-new' }" class="cds--btn cds--btn--primary cds--btn--md">New article&nbsp;<CdsIcon name="Add" /></RouterLink>
        <button type="button" class="cds--btn cds--btn--tertiary cds--btn--md" :disabled="!home?.count" @click="random">Random article&nbsp;<CdsIcon name="Shuffle" class="shuffle" /></button>
      </div>
    </header>
    <form v-if="home?.count" class="search" role="search" @submit.prevent="search">
      <input v-model="q" class="cds--text-input" aria-label="Search the wiki" placeholder="Search the wiki…" autocomplete="off" spellcheck="false" />
      <button type="submit" class="cds--btn cds--btn--secondary cds--btn--md cds--btn--icon-only" aria-label="Search" title="Search"><CdsIcon name="Search" /></button>
    </form>

    <p v-if="error" class="error">{{ error }}</p>
    <cds-skeleton-text v-else-if="!home" paragraph lines="6"></cds-skeleton-text>
    <p v-else-if="!home.count" class="quiet">There are no articles yet.</p>
    <div v-else class="columns">
      <section>
        <h2>Newest articles</h2>
        <ArticleList :articles="home.recent" dates />
      </section>
      <div class="side">
        <section>
          <h2>Categories</h2>
          <ul v-if="categories.length" class="categories">
            <li v-for="c in categories" :key="c.id">
              <RouterLink :to="{ name: 'wiki-category', params: { name: c.tag.name } }"><span class="emoji" aria-hidden="true">{{ c.tag.emoji }}</span>{{ c.tag.name }}</RouterLink>
              <span class="n">{{ c.count }}</span>
            </li>
          </ul>
          <p v-else class="quiet">No article is in a category yet.</p>
        </section>
        <section class="activity">
          <h2>Recent activity</h2>
          <ul>
            <li v-for="(a, i) in home.activity" :key="i">
              <RouterLink v-if="a.slug" :to="{ name: 'wiki-article', params: { slug: a.slug } }">{{ a.title }}</RouterLink><span v-else>{{ a.title }}</span>
              {{ DID[a.action] || a.action }}<template v-if="a.user"> by {{ a.user }}</template>, <time :datetime="a.created_at">{{ formatDate(a.created_at) }}</time>
            </li>
          </ul>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page {
  max-width: 68rem;
  margin: 0 auto;
  padding: 2.5rem 1.5rem 4rem;
}
.head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1rem;
}
.title {
  font-family: var(--garina-serif);
  font-size: 2.625rem;
  font-weight: 600;
  line-height: 1.2;
}
.lead {
  margin-top: 0.25rem;
  font-size: 1.125rem;
}
.lead a,
.activity a,
.categories a {
  text-decoration: none;
}
.lead a:hover,
.activity a:hover,
.categories a:hover {
  text-decoration: underline;
}
.lead strong {
  font-weight: 600;
}
.shuffle {
  width: 1rem;
  height: 1rem;
}
.search {
  display: flex;
  margin-top: 1.5rem;
}
.search input {
  height: 3rem;
}
.columns {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 18rem;
  gap: 2rem 3rem;
  margin-top: 2.5rem;
}
.side {
  display: flex;
  flex-direction: column;
  gap: 2.5rem;
}
h2 {
  padding-bottom: 0.5rem;
  border-bottom: 1px solid var(--cds-border-strong-01);
  font-size: 1rem;
  font-weight: 600;
}
.categories,
.activity ul {
  margin: 0;
  padding: 0;
  list-style: none;
}
.categories li {
  display: flex;
  justify-content: space-between;
  gap: 1rem;
  padding: 0.375rem 0;
}
.emoji {
  display: inline-block;
  min-width: 1.75rem;
}
.n {
  color: var(--cds-text-helper);
  font-family: var(--garina-mono);
}
.activity,
.activity h2 {
  font-size: 0.75rem;
  color: var(--cds-text-secondary);
}
.activity h2 {
  border-bottom-color: var(--cds-border-subtle-01);
}
.activity li {
  padding-top: 0.375rem;
}
.quiet {
  margin-top: 1rem;
  color: var(--cds-text-secondary);
}
.error {
  margin-top: 1rem;
  color: var(--cds-text-error);
}
@media (max-width: 56rem) {
  .columns {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
