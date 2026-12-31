<script setup>
// Any address the site does not have: a search, and the ways on from here.
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { oderian } from '../lib/settings.js'
import AppIcon from '../components/AppIcon.vue'
import ReadingPage from '../components/ReadingPage.vue'

const PAGES = [
  { to: { name: 'lexicon' }, text: 'Dictionary', icon: 'Book', about: 'every word, with its meanings and origin' },
  { to: { name: 'grammar' }, text: 'Grammar', icon: 'WholeWord', about: 'how the language works' },
  { to: { name: 'culture' }, text: 'Culture', icon: 'Amphora', about: 'articles in English on those who speak it' },
  { to: { name: 'works' }, text: 'Works', icon: 'Scroll', about: 'texts to read, and their authors' },
  { to: { name: 'wiki' }, text: 'Encyclopedia', icon: 'Document', about: 'articles on the world around the language' },
  { to: { name: 'about' }, text: 'About', icon: 'Information', about: 'the history of Oderian, and the dictionary in figures' },
]

const route = useRoute()
const router = useRouter()
const q = ref('')
const search = () => router.push({ name: 'lexicon', query: q.value.trim() ? { q: q.value.trim() } : {} })
</script>

<template>
  <ReadingPage>
    <p class="crumb">Error 404</p>
    <h1 class="title word-type">{{ oderian('Ēnu anites laubes') }}</h1>
    <p class="translation" lang="en">Page not found</p>
    <p class="address">There is nothing at <strong>{{ '/' + route.params.pathMatch.join('/') }}</strong>. The address may be mistyped, or the page may have moved or been deleted.</p>

    <form class="search" role="search" @submit.prevent="search">
      <input v-model="q" type="search" class="input" aria-label="Search the dictionary" placeholder="Look up a word or a meaning" autocomplete="off" spellcheck="false" />
      <button type="submit" class="btn btn-secondary btn-icon" aria-label="Search" title="Search"><AppIcon name="Search" /></button>
    </form>

    <nav aria-labelledby="ways-on">
      <h2 id="ways-on" class="title-2">Or go on to</h2>
      <ul>
        <li v-for="p in PAGES" :key="p.text">
          <AppIcon :name="p.icon" />
          <p><RouterLink :to="p.to">{{ p.text }}</RouterLink>: {{ p.about }}</p>
        </li>
      </ul>
    </nav>
    <RouterLink :to="{ name: 'home' }" class="btn btn-primary">Back to the homepage</RouterLink>
  </ReadingPage>
</template>

<style scoped>
.reading-page .title {
  margin-bottom: 0.25rem;
  font-size: clamp(2.5rem, 8vw, 3.75rem);
  font-weight: 500;
  line-height: 1.05;
  &::first-letter { color: var(--color-rubric); }
}
.translation {
  margin-bottom: 1.5rem;
  font-size: 1.375rem;
  font-style: italic;
  color: var(--color-ink-soft);
}
.address {
  font-size: 1.125rem;
  overflow-wrap: anywhere;
}
.search {
  display: flex;
  gap: 0.5rem;
  margin-block: 1.5rem 2.5rem;
}
.search input {
  height: 3rem;
}
ul {
  margin-block: 0.5rem 2rem;
}
li {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  padding: 0.375rem 0;
  color: var(--color-ink-soft);
}
li :deep(svg) {
  flex: none;
}
li a {
  font-size: 1.0625rem;
  font-weight: 600;
}
</style>
