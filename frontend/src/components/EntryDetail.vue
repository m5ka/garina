<script setup>
import CognateList from './CognateList.vue'
import { setTitle } from '../lib/title.js'
import { computed, ref, watch } from 'vue'
import { renderInline, renderMarkdown } from '../lib/markdown.js'
import { captionOf } from '../lib/pictures.js'
import { sentenceText } from '../lib/sentence.js'
import { withoutMarks } from '../lib/scripts.js'
import { useRoute, useRouter } from 'vue-router'
import { ApiError, api } from '../lib/api.js'
import { getEntry } from '../lib/entry.js'
import { SECTIONS, articleRoute } from '../lib/sections.js'
import { store, loadMeta, period, toast } from '../lib/store.js'
import { linkText, oderian, oderianCaption, rasnas } from '../lib/settings.js'
import { affixType, formatDate, formatYear, formsWhat, superscript } from '../lib/format.js'
import ActionMenu from './ActionMenu.vue'
import AppIcon from './AppIcon.vue'
import LoadError from './LoadError.vue'
import VarietyBadge from './VarietyBadge.vue'
import ChoiceModal from './ChoiceModal.vue'
import PlayButton from './PlayButton.vue'
import PeriodTimeline from './PeriodTimeline.vue'
import GlossItem from './GlossItem.vue'
import { stemParts } from '../lib/inflection.js'
import InflectionTables from './InflectionTables.vue'
import EtymologyText from './EtymologyText.vue'
import EntryLinkChip from './EntryLinkChip.vue'
import PictureViewer from './PictureViewer.vue'

// back / forward: null when there is nowhere to go, else the headword there ('' if not known yet)
// seed: the entry's row in the word list, if it has one: its head is shown while the rest loads
// previous / next: whether the word list has a word before / after it
const props = defineProps({ id: Number, seed: Object, back: String, forward: String, previous: Boolean, next: Boolean })
const emit = defineEmits(['close', 'back', 'forward', 'loaded', 'step'])
const route = useRoute()
const router = useRouter()

const entry = ref(null)
const loadedId = ref(null) // (the number of a merged entry leads to another)
const error = ref(null)
const revisions = ref(null)

async function load() {
  error.value = null
  revisions.value = null
  try {
    const { id } = props
    const loaded = await getEntry(id)
    if (id !== props.id) return // another was opened meanwhile
    entry.value = loaded
    loadedId.value = id
    emit('loaded', loaded)
  } catch (e) {
    entry.value = null
    loadedId.value = null
    error.value = e.status === 404 ? new ApiError(404, 'This entry does not exist (any more).') : e
    setTitle(e.status === 404 ? 'Entry not found' : 'Error')
  }
}
watch(() => [props.id, store.session.editor], load, { immediate: true })
watch(() => entry.value && oderian(entry.value.headword), (word) => { if (word) setTitle(word) })

// Without a seed, the entry before stays until the new one is there, so that nothing flickers.
const waiting = computed(() => !entry.value || (props.seed && loadedId.value !== props.id))
const top = computed(() => (waiting.value ? props.seed : entry.value))
const first = computed(() => period(top.value?.first_period))
const isAffix = computed(() => top.value?.kind === 'affix')
const affixKind = computed(() => affixType(top.value?.headword))
// An affix can have hundreds of derived words: show a sample, the rest in the word list.
const DERIVED_PREVIEW = 40
const showAllDerived = ref(false)
watch(() => props.id, () => { showAllDerived.value = false })
const derived = computed(() => {
  const all = entry.value?.derivatives || []
  return showAllDerived.value ? all : all.slice(0, DERIVED_PREVIEW)
})
const notesHtml = computed(() => renderMarkdown(entry.value?.notes, { entryText: linkText(entry.value?.linked_words) }))

// Pictures belong to meanings, but are shown together, floated beside the meanings (as on
// Wiktionary): the first one, small, and the others as a row of tiny thumbnails; each says
// which meaning it shows when the entry has several.
const pictures = computed(() => {
  const out = []
  const parts = entry.value?.parts_of_speech || []
  const meanings = parts.reduce((n, p) => n + p.glosses.length, 0)
  parts.forEach((pos) => {
    const prefix = parts.length > 1 ? `${pos.pos || 'word'} ` : ''
    pos.glosses.forEach((g, gi) => {
      const walk = (gloss, label) => {
        for (const p of gloss.pictures || []) {
          const c = captionOf(p)
          out.push({ ...p, ...c, caption: oderianCaption(c.caption, c.translation), sense: meanings > 1 || label.includes('.') ? `${prefix}${label}` : '', meaning: sentenceText(gloss.text) })
        }
        gloss.subsenses.forEach((s, si) => walk(s, `${label}.${si + 1}`))
      }
      walk(g, String(gi + 1))
    })
  })
  return out
})
const MORE_SHOWN = 3
const viewing = ref(null) // index of the picture opened
const figure = ref(null)
/** “https://en.wikipedia.org/wiki/…” → “en.wikipedia.org” */
function siteOf(url) {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}
// cognates as a tree (the API lists them flat, parents first)
const cognateNodes = computed(() => {
  const list = entry.value?.cognates || []
  const nodes = new Map(list.map((c) => [c.id, { cognate: c, children: [] }]))
  const roots = []
  for (const c of list) (nodes.get(c.parent_id)?.children ?? roots).push(nodes.get(c.id))
  return roots
})
const SOURCES = { classical: 'classical sheet', neo: 'neo-Oderian sheet', manual: 'dictionary app' }

function grammarLine(p) {
  return [p.gender, p.transitivity, p.stem && (p.stem === 'cons stem' ? 'consonant stem' : p.stem)].filter(Boolean).join(' · ')
}

async function copyLink() {
  await navigator.clipboard.writeText(location.origin + `/entry/${entry.value.id}`)
  toast('Link copied')
}

// --- parts of speech in the wrong entry: split one off, or merge the entry into a homonym
const numbered = (e) => oderian(e.headword) + superscript(e.homonym)
const splittable = computed(() => {
  const parts = entry.value?.parts_of_speech.filter((p) => p.glosses.length) || []
  return parts.length > 1 ? parts : []
})
const partOptions = computed(() => splittable.value.map((p) => ({
  value: p.id, label: p.pos || 'part of speech', hint: p.glosses.map((g) => `${g.emoji} ${g.text}`.trim()).join('; '),
})))
// where the entry split off comes from; the values are the API's
const ORIGINS = [
  { value: 'copy', label: 'Same as this entry', help: 'The new entry gets a copy of the etymology, languages, roots and cognates.' },
  { value: 'derived', label: 'Derived from this entry', help: 'The etymology of the new entry is just this word, and it is listed under the derived terms here.' },
]
const splitOrigin = ref('copy')
const homonymOptions = computed(() => entry.value.homonyms.map((h) => ({ value: h.id, label: numbered(h), hint: h.gloss })))
const actions = computed(() => [
  ...(splittable.value.length ? [{ label: 'Split entry…', icon: 'Split', run: () => { splitOrigin.value = 'copy'; choosing.value = 'split' } }] : []),
  ...(entry.value?.homonyms.length ? [{ label: 'Merge entry…', icon: 'Merge', run: () => { choosing.value = 'merge' } }] : []),
])
const working = ref(false)
const choosing = ref('') // the dialog open: split or merge
watch(() => props.id, () => { choosing.value = '' })
async function restructure(id, url, body, done) {
  if (working.value) return
  working.value = true
  try {
    const saved = await api.post(url, body)
    loadMeta() // the number of entries
    store.listVersion++
    toast(...done(saved))
    // unless another entry was opened meanwhile
    if (props.id === id) router.replace({ name: 'entry', params: { id: saved.id }, query: route.query })
  } catch (e) {
    toast('That did not work', { kind: 'error', subtitle: e.message })
    if (e.status === 401) store.signInOpen = true
  } finally {
    working.value = false
  }
}
function split(pos) {
  const { id } = entry.value
  choosing.value = ''
  const etymology = splitOrigin.value
  const subtitle = etymology === 'derived' ? `Its etymology is now just “${oderian(entry.value.headword)}”.` : 'Check the etymology of both entries.'
  restructure(id, `/entries/${id}/split`, { pos_id: pos, etymology }, (e) => [`Split into ${numbered(e)}`, { subtitle }])
}
function merge(into) {
  const { id, headword } = entry.value
  choosing.value = ''
  restructure(id, `/entries/${id}/merge`, { into }, () => [`Merged into one entry ${oderian(headword)}`, { subtitle: 'Check its etymology.' }])
}

async function loadRevisions() {
  revisions.value = await api.get(`/entries/${props.id}/revisions`)
}

const hasEtymology = computed(() => {
  const e = entry.value
  return !!(e.etymology || e.etymology_links.length || e.borrowings.length || e.roots?.length)
})
// Beside the word: where it comes from. Nearly every entry has something there, so the room is kept
// while one loads.
const hasSide = computed(() => waiting.value || hasEtymology.value || !!(entry.value.cognates.length || pictures.value.length))
// Below its meanings: the words and pages it belongs with.
const hasRelated = computed(() => {
  const e = entry.value
  return !!(e.synonyms?.length || e.homonyms.length || e.see_also?.length || e.see_also_entries?.length || e.derivatives.length)
})
// the longest stretch of the headword that cannot be broken: its size follows from it
const longestPart = computed(() => Math.max(...top.value.headword.split(/\s+/).map((w) => w.length)))

function senseNumbers(pos) {
  // numbering restarts for each part of speech
  return pos.glosses.map((_, i) => String(i + 1))
}
const shownStems = (pos) => stemParts(pos.stems, entry.value.headword, pos.inflection || {}, pos.irregular)
</script>

<template>
  <div class="entry">
    <div class="entry-toolbar">
      <div v-if="previous || next" class="steps" role="group" aria-label="Words in the list">
        <button class="btn btn-sm btn-icon" :disabled="!previous" title="Previous word in the list (←)" aria-label="Previous word in the list" @click="emit('step', -1)">
          <AppIcon name="ArrowUp" :size="20" />
        </button>
        <button class="btn btn-sm btn-icon" :disabled="!next" title="Next word in the list (→)" aria-label="Next word in the list" @click="emit('step', 1)">
          <AppIcon name="ArrowDown" :size="20" />
        </button>
      </div>
      <button v-if="back != null" class="btn btn-sm btn-secondary trail" @click="emit('back')"><AppIcon name="ChevronLeft" :size="20" /><span><span :class="{ way: back }">Back{{ back && ' to ' }}</span><span class="word-type">{{ oderian(back) }}</span></span></button>
      <button v-if="forward != null" class="btn btn-sm trail" @click="emit('forward')"><span><span :class="{ way: forward }">Forward{{ forward && ' to ' }}</span><span class="word-type">{{ oderian(forward) }}</span></span><AppIcon name="ChevronRight" :size="20" /></button>
      <span class="spacer"></span>
      <button v-if="entry" class="btn btn-sm copy" aria-label="Copy link" @click="copyLink"><AppIcon name="Link" /><span>Copy link</span></button>
      <RouterLink v-if="entry && store.session.editor" :to="{ name: 'edit', params: { id: entry.id } }" class="btn btn-primary btn-sm">
        <AppIcon name="Edit" />Edit
      </RouterLink>
      <ActionMenu v-if="store.session.editor && actions.length" :items="actions" label="Split or merge this entry" />
      <button class="btn btn-sm btn-icon" title="Close (Esc)" aria-label="Close" @click="emit('close')"><AppIcon name="Close" :size="20" /></button>
    </div>

    <ChoiceModal
      v-if="entry && choosing === 'split'"
      :label="numbered(entry)"
      title="Split entry"
      field="Part of speech to split off"
      :options="partOptions"
      :initial="partOptions.at(-1).value"
      confirm-text="Split"
      @close="choosing = ''"
      @choose="split"
    >
      The part of speech you choose moves, with its meanings, to a new entry <strong>{{ oderian(entry.headword) }}</strong>. Notes, links to other pages and derived terms stay here.
      <template #more>
        <fieldset>
          <legend class="label">Etymology of the new entry</legend>
          <div v-for="o in ORIGINS" :key="o.value" class="choice">
            <input :id="`split-${o.value}`" v-model="splitOrigin" type="radio" name="split-origin" :value="o.value" :aria-describedby="`split-${o.value}-help`" />
            <label :for="`split-${o.value}`">{{ o.label }}</label>
            <p :id="`split-${o.value}-help`" class="help">{{ o.help }}</p>
          </div>
        </fieldset>
      </template>
    </ChoiceModal>
    <ChoiceModal
      v-if="entry && choosing === 'merge'"
      v-slot="{ chosen }"
      :label="numbered(entry)"
      title="Merge entry"
      field="Homonym to merge into"
      :options="homonymOptions"
      confirm-text="Merge"
      danger
      @close="choosing = ''"
      @choose="merge"
    >
      The parts of speech of this entry (#{{ entry.id }}) are added to the homonym you choose (#{{ chosen }}), and their etymologies, notes and links are combined. This entry is then removed, and links to it lead to the homonym.
    </ChoiceModal>

    <div v-if="error" class="pad"><LoadError :error="error" @retry="load" /></div>
    <div v-else-if="!top" class="pad"><div class="skeleton" style="--lines: 8" role="status" aria-label="Loading"></div></div>

    <article v-else class="pad entry-body">
      <div v-if="!waiting && entry.needs_review" class="notice tone-warning review" role="status"><strong>Needs review</strong>{{ entry.review_note || 'Marked for checking.' }}</div>

      <div class="columns" :class="{ plain: !hasSide }">
        <header class="head">
          <div class="name">
            <h1 class="headword" :style="{ '--letters': longestPart }" tabindex="-1">{{ oderian(top.headword) }}<sup v-if="top.homonym">{{ superscript(top.homonym) }}</sup></h1>
            <PlayButton v-if="!waiting && entry.recording" class="listen" :recording="entry.recording" :name="oderian(entry.headword)" :size="24" />
            <p class="rasnas big-rasnas" :title="`${oderian(top.headword)} in the Etruscan alphabet`">{{ rasnas(top.headword) }}</p>
          </div>
          <p v-if="isAffix || top.varieties?.length || top.forms.length" class="kind-line">
            <span v-if="isAffix" class="kind-badge">{{ affixKind }}</span>
            <VarietyBadge v-for="v in top.varieties" :key="v.id" :variety="v" :title="`This ${isAffix ? 'affix' : 'word'} belongs to ${v.name}, a variety of Oderian`" />
            <span v-if="top.forms.length" class="forms">also <strong v-for="(f, i) in top.forms" :key="f">{{ oderian(f) }}{{ i < top.forms.length - 1 ? ', ' : '' }}</strong></span>
          </p>
          <dl v-if="top.variety_forms?.length" class="varieties" aria-label="In varieties of Oderian">
            <div v-for="v in top.variety_forms" :key="v.variety_id">
              <dt><VarietyBadge :variety="{ slug: v.slug, name: v.variety }" /></dt>
              <dd>{{ v.forms.map(oderian).join(', ') }}</dd>
            </div>
          </dl>
          <div class="period-line">
            <PeriodTimeline :first="top.first_period" :last="top.last_period" size="lg" show-names />
          </div>
          <p v-if="top.last_period" class="period-caption">No longer in use after the {{ period(top.last_period)?.name }} period.</p>
        </header>

        <div v-if="waiting" class="main skeleton" style="--lines: 5" role="status" aria-label="Loading"></div>
        <template v-else>
          <div class="main">
            <section v-for="(pos, pi) in entry.parts_of_speech" :key="pos.id" class="pos">
              <h2 class="pos-head">
                <span class="pos-name">{{ isAffix ? (formsWhat(pos.pos) || affixKind) : (pos.pos || 'word') }}</span>
                <span v-if="grammarLine(pos)" class="pos-grammar">{{ grammarLine(pos) }}</span>
              </h2>
              <p v-if="shownStems(pos).length" class="inflection"><span v-for="s in shownStems(pos)" :key="s.label"><span class="k">{{ s.label }}</span> <span class="word-type">{{ oderian(s.form) }}</span></span></p>
              <ol class="senses">
                <GlossItem
                  v-for="(g, gi) in pos.glosses"
                  :key="g.id"
                  :gloss="g"
                  :number="senseNumbers(pos)[gi]"
                  :entry-period="entry.first_period"
                  :entry-date="entry.date_added"
                />
              </ol>
              <InflectionTables v-if="pos.inflection" :inflection="pos.inflection" />
              <p v-else-if="pos.inflection_withheld && !isAffix && store.meta?.inflected_pos.includes(pos.pos)" class="help">No {{ pos.pos === 'verb' ? 'conjugation' : 'declension' }}: {{ pos.inflection_withheld }}.</p>
              <span v-if="pi < entry.parts_of_speech.length - 1" class="visually-hidden">Next part of speech</span>
            </section>
            <section v-if="notesHtml" class="part">
              <h3 class="block-title">Notes</h3>
              <div class="notes" v-html="notesHtml"></div>
            </section>
          </div>
          <div v-if="hasSide" class="side">
            <aside v-if="pictures.length" ref="figure" class="figure" aria-label="Pictures">
              <button type="button" class="figure-main" title="Open the picture" @click="viewing = 0">
                <img :src="pictures[0].thumb" :width="pictures[0].thumb_width" :height="pictures[0].thumb_height" :alt="withoutMarks(pictures[0].caption) || `Picture: ${pictures[0].meaning}`" />
              </button>
              <p v-if="pictures[0].caption || pictures[0].sense" class="figure-caption">
                <span v-if="pictures[0].sense" class="figure-sense" :title="`Meaning ${pictures[0].sense}`">{{ pictures[0].sense }}</span>
                <!-- eslint-disable-next-line vue/no-v-html -- sanitised: bold and italics only -->
                <span class="highlights" v-html="renderInline(pictures[0].caption)"></span>
              </p>
              <!-- eslint-disable-next-line vue/no-v-html -- sanitised: bold and italics only -->
              <p v-if="pictures[0].translation" class="figure-translation highlights" v-html="renderInline(pictures[0].translation)"></p>
              <div v-if="pictures.length > 1" class="figure-more">
                <button v-for="(p, i) in pictures.slice(1, 1 + MORE_SHOWN)" :key="p.id" type="button" class="figure-small" :title="withoutMarks(p.caption) || 'Open the picture'" @click="viewing = i + 1">
                  <img :src="p.thumb" alt="" />
                  <span v-if="i === MORE_SHOWN - 1 && pictures.length > 1 + MORE_SHOWN" class="figure-count">+{{ pictures.length - MORE_SHOWN }}</span>
                </button>
              </div>
            </aside>
            <section v-if="hasEtymology" class="part">
              <h3 class="block-title">Etymology</h3>
              <p class="ety"><EtymologyText :text="entry.etymology" :links="entry.etymology_links" :external="entry.etymology_wiktionary" /></p>
              <p v-if="entry.borrowings.length" class="borrowings">
                <RouterLink
                  v-for="b in entry.borrowings"
                  :key="`${b.language_id}-${b.kind}`"
                  class="borrow-label"
                  :to="{ name: 'lexicon', query: { language: b.language_id, etym_type: b.kind } }"
                  :title="`Other ${{ calque: 'calques of', inherited: 'words inherited from' }[b.kind] || 'words borrowed from'} ${b.language}`"
                >{{ { calque: 'calque of', inherited: 'inherited from' }[b.kind] || 'borrowed from' }} <strong>{{ b.language }}</strong> →</RouterLink>
              </p>
              <p v-if="entry.roots?.length" class="roots">
                <span class="roots-label">{{ entry.roots.length === 1 ? 'Root' : 'Roots' }}</span>
                <span v-for="r in entry.roots" :key="r.id" class="root">
                  <RouterLink :to="{ name: 'lexicon', query: { root: r.id } }" :title="`All words from ${r.form}`" class="root-form">{{ r.form }}</RouterLink>
                  <span v-if="r.meaning" class="root-meaning">‘{{ r.meaning }}’</span>
                  <a v-if="r.url" :href="r.url" target="_blank" rel="noopener noreferrer" class="root-wiki" :title="`${r.form} on Wiktionary`"><AppIcon name="Launch" /><span class="visually-hidden">{{ r.form }} on Wiktionary (opens in a new tab)</span></a>
                </span>
              </p>
            </section>
            <section v-if="cognateNodes.length" class="part">
              <h3 class="block-title">Cognates <span class="count">{{ entry.cognates.length }}</span></h3>
              <CognateList :nodes="cognateNodes" />
            </section>
          </div>
          <div v-if="hasRelated" class="related">
            <section v-if="entry.synonyms?.length" class="part">
              <h3 class="block-title">Synonyms <span class="count">{{ entry.synonyms.length }}</span></h3>
              <div class="chips"><EntryLinkChip v-for="d in entry.synonyms" :key="d.id" :link="d" /></div>
            </section>
            <section v-if="entry.homonyms.length" class="part">
              <h3 class="block-title">Homonyms <span class="count">{{ entry.homonyms.length }}</span></h3>
              <div class="chips"><EntryLinkChip v-for="d in entry.homonyms" :key="d.id" :link="d" /></div>
            </section>
            <section v-if="entry.see_also?.length || entry.see_also_entries?.length" class="part">
              <h3 class="block-title">See also</h3>
              <div v-if="entry.see_also_entries?.length" class="chips"><EntryLinkChip v-for="d in entry.see_also_entries" :key="d.id" :link="d" /></div>
              <ul v-if="entry.see_also?.length" class="see-also">
                <li v-for="(l, i) in entry.see_also" :key="i">
                  <template v-if="l.article">
                    <RouterLink :to="articleRoute(l.article)">{{ l.label || l.article.title }}</RouterLink>
                    <span class="site">{{ SECTIONS[l.article.section].article }}</span>
                  </template>
                  <template v-else>
                    <a :href="l.url" target="_blank" rel="noopener noreferrer">{{ l.label || siteOf(l.url) }}<AppIcon name="Launch" class="ext" /></a>
                    <span v-if="l.label" class="site">{{ siteOf(l.url) }}</span>
                  </template>
                </li>
              </ul>
            </section>
            <section v-if="entry.derivatives.length" class="part">
              <h3 class="block-title">
                {{ isAffix ? `Words formed with ${oderian(entry.headword)}` : 'Derived terms' }}
                <span class="count">{{ entry.derivatives.length }}</span>
              </h3>
              <div class="chips"><EntryLinkChip v-for="d in derived" :key="d.id" :link="d" /></div>
              <p v-if="entry.derivatives.length > 5" class="more-derived">
                <button v-if="entry.derivatives.length > DERIVED_PREVIEW && !showAllDerived" type="button" class="btn-link" @click="showAllDerived = true">Show all {{ entry.derivatives.length }}</button>
                <RouterLink :to="{ name: 'lexicon', query: { formed_with: entry.id } }">Sort and filter them in the word list →</RouterLink>
              </p>
            </section>
          </div>
        </template>
      </div>
      <PictureViewer v-if="viewing !== null" :pictures="pictures" :start="viewing" :thumb="(i) => figure?.querySelectorAll('button')[i]" @close="viewing = null" />

      <template v-if="!waiting">
      <footer class="meta">
        <span class="mono">#{{ entry.id }}</span>
        <span v-if="entry.date_added">coined <time :datetime="entry.date_added">{{ formatDate(entry.date_added, 'long') }}</time></span>
        <span>from the {{ SOURCES[entry.source] }}</span>
        <template v-if="store.session.editor">
          <span>last saved {{ formatDate(entry.updated_at) }}</span>
          <button v-if="!revisions" class="btn-link" @click="loadRevisions">history</button>
        </template>
      </footer>
      <ul v-if="revisions" class="revisions">
        <li v-if="!revisions.length">No edits made in the app yet.</li>
        <li v-for="r in revisions" :key="r.id">{{ formatDate(r.created_at) }} {{ new Date(r.created_at).toLocaleTimeString('en-GB', { timeStyle: 'short' }) }} — {{ r.action }} by {{ r.user || 'unknown' }}</li>
      </ul>
      </template>
    </article>
  </div>
</template>

<style scoped>
.see-also {
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
}
.chips + .see-also {
  margin-top: 0.625rem;
}
.see-also a {
  color: var(--color-link);
  text-decoration: none;
}
.see-also a:hover {
  text-decoration: underline;
}
.see-also .ext {
  width: 0.75rem;
  height: 0.75rem;
  margin-left: 0.25rem;
  vertical-align: -0.05em;
}
.see-also .site {
  margin-left: 0.5rem;
  font-size: 0.75rem;
  color: var(--color-ink-faint);
}
.entry-toolbar {
  position: sticky;
  top: 0;
  z-index: 5;
  display: flex;
  align-items: center;
  gap: 0.25rem;
  padding: 0.75rem 1rem 0.5rem;
  background: var(--color-raised);
}
.spacer {
  flex: 1;
}
/* Up and down the word list, not to be taken for back and forward: beside the dialog where there is
   room for it (its width is in EntryDialog), else at the start of the toolbar. */
.steps {
  display: flex;
  flex: none;
  gap: 0.25rem;
}
@media (min-width: 78rem) { /* (these rem are the browser's, smaller than the page's) */
  .steps {
    position: fixed;
    top: calc(4.5dvh + 3.75rem); /* level with the headword */
    right: calc(50% + 30rem + 0.75rem);
    flex-direction: column;
    padding: 0.25rem;
    border-radius: 1.5rem;
    /* part of the dimmed page rather than of the dialog: the scrim is dark in both themes */
    background: oklch(0 0 0 / 0.2);
    --color-focus: white;
    .btn {
      --btn-text: oklch(1 0 0 / 0.85);
      &:hover { background: oklch(1 0 0 / 0.15); }
      &:disabled { --btn-text: oklch(1 0 0 / 0.35); background: transparent; }
    }
    /* while the dialog moves in, it would cut them off */
    animation: steps-in 0.15s 0.25s backwards;
  }
}
@keyframes steps-in {
  from { opacity: 0; }
}
.trail {
  min-width: 0;
  gap: 0.25rem;
  > svg { flex: none; }
  /* one run of text, so that both typefaces stand on its baseline */
  > span { overflow: hidden; text-overflow: ellipsis; }
  .word-type { font-size: 1.0625rem; }
}
.pad {
  padding: 0.5rem 2.5rem 1.75rem;
}
.review {
  max-width: none;
  margin-bottom: 1.5rem;
}
.name {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0 1.25rem;
  margin-bottom: 0.75rem;
}
.headword {
  font-family: var(--font-word);
  /* as large as there is room for its longest part */
  font-size: clamp(1.5rem, min(1.6rem + 8cqi, 100cqi / (var(--letters) * 0.5)), 4.5rem);
  line-height: 1.05;
  font-weight: 500;
  overflow-wrap: anywhere;
  outline: 0;
  sup { font-size: 0.5em; }
}
.listen {
  align-self: center;
  margin-left: -0.75rem; /* with the headword, not between it and the Etruscan */
}
.big-rasnas {
  font-size: 1.375rem;
  color: var(--color-ink-soft);
}
.period-caption {
  margin-top: 0.5rem;
  color: var(--color-ink-soft);
}
/* On the left everything about the word itself, one below the other; on the right, from the top on,
   where it comes from. Neither waits for the other to end. In a narrow dialog its origin stands
   between the meanings and the related words, which can be many. */
.columns {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 0 2rem;
}
.head {
  container-type: inline-size; /* the size of the headword */
}
.side {
  display: flow-root;
  margin-top: 1.75rem;
  padding: 1.25rem;
  border-radius: var(--radius-panel);
  background: var(--color-surface);
}
@container entry (min-width: 44rem) {
  .columns:not(.plain) {
    grid-template: 'head side' auto 'main side' auto 'related side' 1fr / minmax(0, 1fr) 19rem;
    .head { grid-area: head; }
    .main { grid-area: main; }
    .side { grid-area: side; align-self: start; margin-top: 0; }
    .related { grid-area: related; }
    .figure { float: none; width: auto; margin: 0 0 1.25rem; }
  }
}
.pos {
  margin-top: 1.75rem;
}
.pos-head {
  display: flex;
  gap: 0.75rem;
  align-items: baseline;
  font-size: 1rem;
  font-weight: 400;
  padding-bottom: 0.25rem;
}
.pos-name {
  font-weight: 700;
  font-size: 1.125rem;
}
.pos-grammar {
  font-style: italic;
  color: var(--color-ink-soft);
}
.inflection {
  display: flex;
  flex-wrap: wrap;
  gap: 0 1rem;
  margin-bottom: 0.5rem;
  font-size: 0.875rem;
}
.k {
  font-style: italic;
  color: var(--color-ink-faint);
  margin-right: 0.25rem;
}

.part {
  margin-top: 1.75rem;
}
.side > .part:first-child,
.side > .figure + .part {
  margin-top: 0;
}
.block-title {
  font-size: 1.0625rem;
  font-weight: 700;
  margin-bottom: 0.375rem;
}
.ety {
  font-size: 1rem;
  line-height: 1.6;
}
.notes {
  line-height: 1.6;
  :deep(p + p),
  :deep(ul),
  :deep(ol) {
    margin-top: 0.75rem;
  }
  :deep(ul),
  :deep(ol) {
    padding-left: 1.5rem;
  }
  :deep(ul) {
    list-style: disc;
  }
  :deep(ol) {
    list-style: decimal;
  }
  :deep(em) {
    font-style: italic;
  }
  :deep(strong) {
    font-weight: 600;
  }
  :deep(code) {
    font-family: var(--font-data);
  }
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}
.meta {
  margin-top: 2.5rem;
  display: flex;
  flex-wrap: wrap;
  gap: 0.25rem 1rem;
  font-size: 0.75rem;
  color: var(--color-ink-faint);
}
.revisions {
  margin-top: 0.5rem;
  font-size: 0.75rem;
  color: var(--color-ink-soft);
}
.kind-line {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0.5rem;
  /* belongs to the headword above; the same space as under a headword before the period bar */
  margin: 0 0 0.75rem;
  color: var(--color-ink-soft);
}
.kind-badge {
  padding: 0 0.5rem;
  border-radius: 0.75rem;
  background: var(--color-fill);
  color: var(--color-ink);
  font-size: 0.75rem;
  line-height: 1.25rem;
}
.forms strong {
  font-family: var(--font-word);
  font-weight: 500;
  color: var(--color-ink);
}
/* a line for each variety: its badge, then its forms, lined up below each other */
.varieties {
  display: grid;
  grid-template-columns: fit-content(50%) minmax(0, 1fr);
  align-items: baseline;
  gap: 0.375rem 0.625rem;
  margin: 0 0 1rem;
}
.varieties > div {
  display: contents;
}
.varieties dd {
  margin: 0;
  font-family: var(--font-word);
  font-size: 1.0625rem;
  font-weight: 600;
  overflow-wrap: anywhere;
}
.block-title .count {
  margin-left: 0.375rem;
  color: var(--color-ink-faint);
  font-family: var(--font-data);
  font-weight: 400;
}
.more-derived {
  display: flex;
  flex-wrap: wrap;
  gap: 1rem;
  margin-top: 0.75rem;
  font-size: 0.875rem;
}
.more-derived a {
  color: var(--color-link);
}
.borrowings {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-top: 0.75rem;
}
.borrow-label {
  padding: 0.125rem 0.625rem;
  border-radius: 1rem;
  background: var(--color-fill);
  color: var(--color-ink);
  font-size: 0.8125rem;
  text-decoration: none;
}
.borrow-label:hover {
  background: var(--color-fill-strong);
  text-decoration: underline;
}
.roots {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0.25rem 1rem;
  margin-top: 0.5rem;
  font-size: 0.875rem;
}
.roots-label {
  color: var(--color-ink-soft);

}
.root {
  display: inline-flex;
  align-items: baseline;
  gap: 0.35rem;
}
.root-form {
  font-style: italic;
  font-weight: 600;
  text-decoration: none;
  border-bottom: 1px dotted currentColor;
}
.root-form:hover {
  border-bottom-style: solid;
}
.root-meaning {
  color: var(--color-ink-soft);
}
.root-wiki {
  display: inline-flex;
  align-self: center;
  color: var(--color-link);
}
.root-wiki svg {
  width: 0.75rem;
  height: 0.75rem;
}
/* --- pictures: floated beside the meanings, small; opened large on a click --- */
.entry-body {
  container: entry / inline-size;
}
.figure {
  float: right;
  clear: right;
  width: clamp(7rem, 28cqi, 11rem);
  margin: 0 0 1rem 1.5rem;
  font-size: 0.75rem;
}
.figure-main {
  display: block;
  overflow: hidden;
  width: 100%;
  border-radius: 1rem;
  background: var(--color-fill);
  cursor: zoom-in;
}
.figure-main img {
  display: block;
  width: 100%;
  height: auto;
  max-height: 14rem;
  object-fit: contain;
}
.figure-caption {
  margin-top: 0.375rem;
  color: var(--color-ink);
  font-size: 0.875rem;
  line-height: 1.35;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.figure-translation {
  margin-top: 0.125rem;
  color: var(--color-ink-soft);
  font-size: 0.75rem;
  font-style: italic;
  :deep(em) { font-style: normal; } /* still stands out */
  line-height: 1.35;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
@container entry (max-width: 26rem) {
  .figure-translation {
    grid-column: 2;
  }
}
.figure-sense {
  margin-right: 0.25rem;
  padding: 0 0.3rem;
  border-radius: 0.5rem;
  background: var(--color-fill);
  color: var(--color-ink);
  font-variant-numeric: tabular-nums;
}
.figure-more {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 0.25rem;
  margin-top: 0.5rem;
}
.figure-small {
  position: relative;
  aspect-ratio: 1;
  border-radius: 1rem;
  background: var(--color-fill);
  cursor: zoom-in;
  overflow: hidden;
}
.figure-small img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.figure-count {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  background: rgb(22 22 22 / 0.6);
  color: #fff;
  font-size: 0.875rem;
  font-weight: 600;
}
/* narrow: no float; the picture beside its caption */
@container entry (max-width: 26rem) {
  .figure {
    float: none;
    width: auto;
    margin: 0 0 1.25rem;
    display: grid;
    grid-template-columns: 7rem 1fr;
    grid-template-rows: auto 1fr;
    gap: 0 0.75rem;
    align-items: start;
  }
  .figure-main {
    grid-row: 1 / span 2; /* the caption and its translation stay together beside it */
  }
  .figure-caption {
    margin-top: 0;
  }
  .figure-more {
    grid-column: 1;
  }
}
@container entry (max-width: 34rem) {
  .timeline--lg { gap: 0.375rem 1rem; }
}
@media (max-width: 640px) {
  .pad { padding: 0.25rem 1.25rem 2rem; }
  .entry-toolbar { padding-inline: 0.5rem; }
  .copy span { display: none; }
  /* only the word beside its arrow (“Back to” is still read out) */
  .trail { padding-inline: 0.5rem; }
  .way { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
}
</style>
