<script setup>
// The homepage: the map of the Oder with the search on it, the word of the day, the calendar, and what
// is new in each part of the site.
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../lib/api.js'
import { nightAt, nightDate, useNow } from '../lib/night.js'
import { store, period } from '../lib/store.js'
import { setTitle } from '../lib/title.js'
import { oderian } from '../lib/settings.js'
import { formatYear, superscript } from '../lib/format.js'
import { grammarLines } from '../lib/rows.js'
import AppIcon from '../components/AppIcon.vue'
import EtymologyText from '../components/EtymologyText.vue'
import GlossText from '../components/GlossText.vue'
import LoadError from '../components/LoadError.vue'
import RiverMap from '../components/RiverMap.vue'
import WorkByline from '../components/WorkByline.vue'

// by itself, since the astronomy it needs is large
const CalendarWidget = defineAsyncComponent(() => import('../components/CalendarWidget.vue'))

setTitle()
const router = useRouter()
const home = ref(null)
// the word of the day changes with the Oderian date, at dusk where the visitor is
const now = useNow()
const night = computed(() => nightDate(nightAt(now.value)))
const error = ref(null)
async function load() {
  error.value = null
  try {
    const asked = night.value
    const answer = await api.get('/home', { night: asked })
    if (asked === night.value) home.value = answer
  } catch (e) {
    error.value = e
  }
}
onMounted(load)
watch(night, load)

const q = ref('')
const searchInput = ref(null)
const search = () => router.push({ name: 'lexicon', query: q.value.trim() ? { q: q.value.trim() } : {} })
function onKey(e) {
  if (e.key !== '/' || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return
  if (document.querySelector('dialog:modal') || ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)) return
  e.preventDefault()
  searchInput.value?.focus()
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))

const word = computed(() => home.value?.word)
const meanings = computed(() => word.value.parts_of_speech.flatMap((p) => p.glosses).slice(0, 3))
const wordOf = (r) => oderian(r.headword) + superscript(r.homonym)
const firstMeaning = (r) => r.glosses[0]
const entry = (id) => ({ name: 'entry', params: { id } })

// each period as wide as it was long
const periods = computed(() => store.meta.periods.map((p) => ({
  ...p, years: (p.end_year ?? new Date().getFullYear()) - p.start_year,
})))
</script>

<template>
  <div class="home">
    <RiverMap>
      <div class="cartouche">
        <h1 class="word-type">{{ oderian('wadgaris') }}</h1>
        <p>Oderian is the language of the traders on the river Oder, written since the 5th century BC and still growing. <RouterLink :to="{ name: 'about' }">Read its history</RouterLink></p>
        <form role="search" @submit.prevent="search">
          <label for="home-search" class="visually-hidden">Search the dictionary</label>
          <input id="home-search" ref="searchInput" v-model="q" type="search" autocomplete="off" spellcheck="false" placeholder="Look up a word or a meaning" title="Press / to search" />
          <button type="submit" class="btn btn-primary btn-icon" aria-label="Search" title="Search"><AppIcon name="Search" :size="20" /></button>
        </form>
        <RouterLink :to="{ name: 'lexicon' }">Browse all {{ store.meta.entry_count.toLocaleString('en-GB') }} words</RouterLink>
      </div>
    </RiverMap>

    <div class="widgets">
      <section class="word-of-day" aria-labelledby="word-title">
        <header>
          <h2 id="word-title" class="title-3">Word of the day</h2>
          <RouterLink v-if="store.session.editor" :to="{ name: 'word-days' }">Plan the coming days</RouterLink>
        </header>
        <template v-if="word">
          <p class="headword"><RouterLink :to="entry(word.id)" class="word-type">{{ wordOf(word) }}</RouterLink></p>
          <ul class="meanings">
            <li v-for="(g, i) in meanings" :key="i"><span v-if="g.emoji" aria-hidden="true">{{ g.emoji }}&nbsp;</span><GlossText :text="g.text.replace(/:\s*$/, '')" /></li>
          </ul>
          <p v-if="word.etymology" class="origin"><EtymologyText :text="word.etymology" :links="word.etymology_links" :external="word.etymology_wiktionary" /></p>
          <p class="grammar"><i>{{ grammarLines(word).join(', ') }}</i><span v-if="period(word.first_period)">{{ period(word.first_period).name }}, since {{ formatYear(period(word.first_period).start_year) }}</span></p>
        </template>
        <LoadError v-else-if="error" class="failed" :error="error" @retry="load" />
        <p v-else-if="home" class="grammar">The dictionary has no word to show yet.</p>
        <span v-else class="spinner" role="status" aria-label="Loading"></span>
      </section>

      <CalendarWidget />

      <template v-if="home">
        <section class="newest" aria-labelledby="newest-title">
          <h2 id="newest-title" class="title-2">Newest words</h2>
          <ul>
            <li v-for="r in home.recent" :key="r.id">
              <RouterLink :to="entry(r.id)">
                <span class="word-type">{{ wordOf(r) }}</span>
                <span v-if="firstMeaning(r)" class="meaning"><GlossText :text="firstMeaning(r).text.replace(/:\s*$/, '')" /></span>
              </RouterLink>
            </li>
          </ul>
          <RouterLink :to="{ name: 'lexicon', query: { sort: '-date' } }">All words, newest first</RouterLink>
        </section>

        <div class="reading">
          <section v-if="home.sentence" class="sentence" aria-labelledby="sentence-title">
            <h2 id="sentence-title" class="title-2">A sentence for today</h2>
            <blockquote class="word-type">{{ oderian(home.sentence.text.replace(/\*+/g, '')) }}</blockquote>
            <p class="translation">{{ home.sentence.translation.replace(/\*+/g, '') }}</p>
            <p>From the entry <RouterLink :to="entry(home.sentence.entry_id)" class="word-type">{{ oderian(home.sentence.headword) }}</RouterLink></p>
          </section>
          <section v-if="home.culture.length" aria-labelledby="culture-title">
            <h2 id="culture-title" class="title-2"><RouterLink :to="{ name: 'culture' }">Culture</RouterLink></h2>
            <ul>
              <li v-for="a in home.culture" :key="a.slug">
                <RouterLink :to="{ name: 'culture-article', params: { slug: a.slug } }">{{ a.title }}</RouterLink>
                <p class="excerpt">{{ a.excerpt }}</p>
              </li>
            </ul>
          </section>
          <section v-if="home.works.length" aria-labelledby="works-title">
            <h2 id="works-title" class="title-2"><RouterLink :to="{ name: 'works' }">Works</RouterLink></h2>
            <ul>
              <li v-for="w in home.works" :key="w.slug">
                <RouterLink :to="{ name: 'works-item', params: { slug: w.slug } }">{{ w.title }}</RouterLink>
                <WorkByline :work="w" />
              </li>
            </ul>
          </section>
          <section v-if="home.articles.length" aria-labelledby="articles-title">
            <h2 id="articles-title" class="title-2"><RouterLink :to="{ name: 'wiki' }">Encyclopedia</RouterLink></h2>
            <ul>
              <li v-for="a in home.articles" :key="a.slug">
                <RouterLink :to="{ name: 'wiki-article', params: { slug: a.slug } }">{{ a.title }}</RouterLink>
                <p class="excerpt">{{ a.excerpt }}</p>
              </li>
            </ul>
          </section>
        </div>
      </template>
    </div>

    <nav class="periods" aria-labelledby="periods-title">
      <h2 id="periods-title" class="title-2">Words by the period they first appear in</h2>
      <ol>
        <li v-for="p in periods" :key="p.slug" :class="`period-${p.slug}`" :style="{ flexGrow: p.years }">
          <RouterLink :to="{ name: 'lexicon', query: { origin: p.slug } }"><b>{{ p.name }}</b><span>{{ formatYear(p.start_year) }} – {{ formatYear(p.end_year) }}</span></RouterLink>
        </li>
      </ol>
    </nav>
  </div>
</template>

<style scoped>
/* --- on the map: what this is, and the search --- */
.cartouche {
  position: absolute;
  top: 50%;
  left: max(1.25rem, min((100% - 76rem) / 2, 3vw)); /* clear of the Baltic's name */
  width: min(26rem, 32vw);
  translate: 0 -50%;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 1rem;
  padding: 1.75rem 2rem 1.875rem;
  border-radius: 2rem;
  background: var(--color-page);

  h1 {
    font-size: 3.75rem;
    line-height: 1;
    &::first-letter { color: var(--color-rubric); }
  }
  p { font-size: 1.0625rem; }
  > a { justify-self: start; } /* only as wide as its text, so that a click just below the search does not hit it */
  form {
    display: flex;
    align-items: center;
    height: 3.25rem;
    padding: 0 0.375rem 0 1.125rem;
    border: 1.5px solid var(--color-line-strong);
    border-radius: 2rem;
    &:focus-within {
      border-color: var(--color-accent);
      outline: 4px solid color-mix(in oklab, var(--color-accent) 28%, transparent);
    }
  }
  .btn-primary { --btn-text: var(--color-on-accent); }
  input {
    flex: 1;
    min-width: 0;
    height: 100%;
    background: none;
    font-size: 1.0625rem;
    outline: 0;
    text-overflow: ellipsis;
  }
}

/* --- widgets --- */
.widgets {
  display: grid;
  grid-template-columns: repeat(12, minmax(0, 1fr));
  gap: 3.5rem 1.5rem;
  max-width: 76rem;
  margin: 0.5rem auto 0;
  padding-inline: 1.25rem;
}
.word-of-day .failed { /* on the blue */
  --color-page: light-dark(#1f3f9f, #2b3a7c);
  --color-ink: #fff;
  --color-ink-soft: #ffffffd9;
  --color-rubric: #fff;
  --color-accent: #fff;
  --color-on-accent: var(--color-page);
}
.word-of-day {
  grid-column: span 8;
  display: flex;
  flex-direction: column;
  min-height: 21rem;
  padding: 1.75rem 2.25rem;
  border-radius: 2rem;
  background: light-dark(#1f3f9f, #2b3a7c);
  color: #fff;

  header {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 0 1rem;
  }
  a { color: inherit; }
  :focus-visible { outline-color: #fff; }
  .headword {
    margin-top: 0.75rem;
    font-size: clamp(3rem, 7vw, 5.75rem);
    line-height: 1.05;
    overflow-wrap: anywhere;
    a { text-decoration: none; }
    a:hover { text-decoration: underline; text-decoration-thickness: 0.04em; }
  }
  .meanings {
    margin-block: 1.25rem;
    font-size: 1.3125rem;
    line-height: 1.4;
  }
  .origin {
    margin-bottom: 1.25rem;
    color: #dbe2fa;
    overflow-wrap: anywhere;
    :deep(a) { color: #fff; }
  }
  .grammar {
    display: flex;
    flex-wrap: wrap;
    gap: 0 1.25rem;
    margin-top: auto;
    color: #dbe2fa;
  }
  .meanings :deep(.grammar) { color: #c5d0f5; }
}
.calendar { grid-column: span 4; }

.newest {
  grid-column: span 5;
  > a { display: inline-block; margin-top: 0.75rem; }
  li a {
    display: flex;
    align-items: baseline;
    gap: 0.75rem;
    margin-inline: -0.75rem;
    padding: 0.3125rem 0.75rem;
    border-radius: var(--radius-control);
    color: inherit;
    text-decoration: none;
    &:hover { background: var(--color-surface); }
  }
  li .word-type { flex: none; max-width: 60%; font-size: 1.375rem; line-height: 1.25; }
  .meaning {
    overflow: hidden;
    color: var(--color-ink-soft);
    text-overflow: ellipsis;
    white-space: nowrap;
  }
}
.newest .title-2,
.reading .title-2 { margin-bottom: 0.625rem; }
.reading {
  grid-column: 7 / -1;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-content: start;
  gap: 2.5rem 1.5rem;

  section:first-child { grid-column: 1 / -1; }
  h2 a { color: inherit; text-decoration: none; &:hover { text-decoration: underline; } }
  li + li { margin-top: 0.75rem; }
  li > a { font-size: 1.0625rem; font-weight: 600; text-decoration: none; &:hover { text-decoration: underline; } }
  li :deep(p) { color: var(--color-ink-soft); }
}
/* a large quotation mark in the scribe's red, with the sentence beside it */
.sentence {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  column-gap: 1rem;

  > * { grid-column: 2; }
  > h2 { grid-column: 1 / -1; }
  &::before {
    content: '“' / '';
    grid-area: 2 / 1 / span 3;
    height: 0; /* the glyph hangs from the top and does not stretch the rows */
    color: var(--color-rubric);
    font-family: var(--font-word);
    font-size: 8rem;
    font-weight: 500;
    line-height: 0.8;
  }
  blockquote {
    font-size: 2.125rem;
    line-height: 1.2;
    text-wrap: balance;
  }
  .translation {
    margin-block: 0.5rem 0.625rem;
    font-size: 1.1875rem;
    font-style: italic;
  }
}
.excerpt {
  display: -webkit-box;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

/* --- the periods, to scale --- */
.periods {
  max-width: 76rem;
  margin: 4rem auto 0;
  padding: 0 1.25rem 4rem;
  ol {
    display: flex;
    margin-top: 0.875rem;
  }
  li { flex-basis: 0; min-width: 0; }
  a {
    display: grid;
    padding: 0.625rem 1rem 0.625rem 0;
    border-top: 0.75rem solid var(--period);
    color: var(--color-ink-soft);
    text-decoration: none;
    b { color: var(--period); font-size: 1.125rem; }
    &:hover b { text-decoration: underline; }
  }
}

@media (max-width: 70rem) {
  .cartouche {
    position: static;
    width: auto;
    margin: 1rem;
    translate: none;
  }
  .word-of-day,
  .calendar,
  .newest,
  .reading { grid-column: 1 / -1; }
  .widgets { row-gap: 2.5rem; }
  .word-of-day { min-height: 0; padding: 1.5rem 1.625rem; }
  .calendar { margin-top: -1.25rem; }
}
@media (max-width: 40rem) {
  .reading { grid-template-columns: minmax(0, 1fr); }
  .cartouche { padding: 1.25rem 1.375rem; }
  .periods ol { flex-direction: column; }
  .periods a { padding: 0.375rem 0 0.375rem 0.875rem; border-top: 0; border-left: 0.75rem solid var(--period); }
}
</style>
