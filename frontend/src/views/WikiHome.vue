<script setup>
// The front page of the encyclopedia, and of Culture: how many articles, a random one, the categories, the newest articles
// and, more quietly, what was changed lately.
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../lib/api.js'
import { store, tagById, toast } from '../lib/store.js'
import { SECTIONS, articleRoute } from '../lib/sections.js'
import { formatDate } from '../lib/format.js'
import ArticleList from '../components/ArticleList.vue'
import AppIcon from '../components/AppIcon.vue'
import LoadError from '../components/LoadError.vue'

const route = useRoute()
const router = useRouter()
const section = SECTIONS[route.meta.section] // (another section gets another instance: see App.vue)
const home = ref(null)
const error = ref(null)
const q = ref('')

async function load() {
  error.value = null
  try {
    home.value = await api.get(`/${section.key}/home`)
  } catch (e) {
    error.value = e
  }
}
onMounted(load)
watch(() => [store.session.editor, store.session.display_name], load)

const categories = computed(() => (home.value?.categories || [])
  .map((c) => ({ ...c, tag: tagById(c.id) })).filter((c) => c.tag)
  .sort((a, b) => a.tag.name.localeCompare(b.tag.name)))
const DID = { created: 'added', updated: 'edited', deleted: 'deleted' }

async function random() {
  try {
    const { slug } = await api.get(`/${section.key}/random`)
    router.push(articleRoute({ slug }, section.key))
  } catch (e) {
    toast('No random article', { kind: 'error', subtitle: e.message })
  }
}
function search() {
  router.push({ name: `${section.key}-all`, query: q.value.trim() ? { q: q.value.trim() } : {} })
}
</script>

<template>
  <div class="page">
    <header class="head">
      <div>
        <h1 class="title">{{ section.name }}</h1>
        <p v-if="home" class="lead">
          <RouterLink :to="{ name: `${section.key}-all` }"><strong>{{ home.count.toLocaleString('en-GB') }}</strong> {{ home.count === 1 ? 'article' : 'articles' }}</RouterLink>
        </p>
      </div>
      <div class="button-row">
        <RouterLink v-if="store.session.editor" :to="{ name: `${section.key}-new` }" class="btn btn-primary">New article&nbsp;<AppIcon name="Add" /></RouterLink>
        <button type="button" class="btn btn-outline" :disabled="!home?.count" @click="random">Random article&nbsp;<AppIcon name="Shuffle" class="shuffle" /></button>
      </div>
    </header>
    <form v-if="home?.count" class="search" role="search" @submit.prevent="search">
      <input v-model="q" class="input" :aria-label="`Search ${section.inText}`" :placeholder="`Search ${section.inText}…`" autocomplete="off" spellcheck="false" />
      <button type="submit" class="btn btn-secondary btn-icon" aria-label="Search" title="Search"><AppIcon name="Search" /></button>
    </form>

    <LoadError v-if="error" :error="error" @retry="load" />
    <div v-else-if="!home" class="skeleton" style="--lines: 6" role="status" aria-label="Loading"></div>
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
              <RouterLink :to="{ name: `${section.key}-category`, params: { name: c.tag.name } }"><span class="emoji" aria-hidden="true">{{ c.tag.emoji }}</span>{{ c.tag.name }}</RouterLink>
              <span class="n">{{ c.count }}</span>
            </li>
          </ul>
          <p v-else class="quiet">No article is in a category yet.</p>
        </section>
        <section class="activity">
          <h2>Recent activity</h2>
          <ul>
            <li v-for="(a, i) in home.activity" :key="i">
              <RouterLink v-if="a.slug" :to="articleRoute(a, section.key)">{{ a.title }}</RouterLink><span v-else>{{ a.title }}</span>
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
  font-size: 2.25rem;
  font-weight: 700;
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
  gap: 0.5rem;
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
  margin-bottom: 0.25rem;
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
  color: var(--color-ink-faint);
  font-family: var(--font-data);
}
.activity,
.activity h2 {
  font-size: 0.75rem;
  color: var(--color-ink-soft);
}
.activity li {
  padding-top: 0.375rem;
}
.quiet {
  margin-top: 1rem;
  color: var(--color-ink-soft);
}
@media (max-width: 56rem) {
  .columns {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
