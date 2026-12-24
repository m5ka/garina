<script setup>
// The editor's popup for a link: to a dictionary entry or a wiki article (found by typing), or to
// a web page. Picking one inserts the link at once; an existing link is changed with “Update”.
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { api } from '../lib/api.js'
import { superscript } from '../lib/format.js'
import { oderian, respelled } from '../lib/settings.js'
import { linkTarget, plainLinkText, webUrl } from '../lib/mdlink.js'
import AppCombobox from './AppCombobox.vue'
import CdsIcon from './CdsIcon.vue'

const props = defineProps({
  kind: { type: String, default: 'entry' }, // entry | article | web
  text: { type: String, default: '' }, // the text selected, or of the link being changed
  href: { type: String, default: '' }, // the link being changed
  label: { type: String, default: '' }, // what it leads to now
})
const emit = defineEmits(['insert', 'remove', 'close'])

const KINDS = [['entry', 'Dictionary entry'], ['article', 'Wiki article'], ['web', 'Web page']]
const existing = computed(() => !!props.href)
const kind = ref(props.kind)
const text = ref(plainLinkText(props.text))
const target = ref(props.href)
const targetLabel = ref(props.label)
const url = ref(existing.value && linkTarget(props.href).kind === 'web' ? props.href : '')
const problem = ref('')
const box = ref(null)

watch(() => props.label, (l) => { if (target.value === props.href) targetLabel.value = l })

async function findEntries(q) {
  const page = await api.get('/entries', { q, kind: 'all', limit: 12, respelled: respelled.value })
  return page.items.map((r) => ({
    value: r.id, serif: true, label: oderian(r.headword) + superscript(r.homonym), text: r.headword, href: `/entry/${r.id}`,
    hint: r.glosses[0] ? `${r.glosses[0].emoji} ${r.glosses[0].text}`.trim() : '',
  }))
}
async function findArticles(q) {
  const page = await api.get('/wiki/articles', { q, limit: 12 })
  return page.items.map((a) => ({ value: a.slug, label: a.title, text: a.title, hint: a.excerpt.slice(0, 80), href: `/wiki/${a.slug}` }))
}

async function focusSearch() {
  await nextTick()
  const input = box.value?.querySelector('.target input')
  if (!input) return
  input.focus()
  input.select()
  if (kind.value !== 'web' && input.value) input.dispatchEvent(new Event('input')) // look for the selected word
}
onMounted(focusSearch)
watch(kind, focusSearch)

function pick(o) {
  problem.value = ''
  target.value = o.href
  targetLabel.value = o.label
  if (existing.value) return
  emit('insert', { text: text.value.trim() || o.text, href: o.href })
}
function submit() {
  let href = target.value
  if (kind.value === 'web') {
    href = webUrl(url.value)
    if (!href) {
      problem.value = 'Paste an address starting with https://'
      return
    }
  } else if (!href || linkTarget(href).kind !== kind.value) {
    problem.value = 'Choose one from the list.'
    return
  }
  emit('insert', { text: text.value.trim() || targetLabel.value || href, href })
}
const current = computed(() => (target.value && linkTarget(target.value).kind === kind.value ? targetLabel.value || target.value : ''))
</script>

<template>
  <form ref="box" class="md-popup" role="dialog" aria-label="Link" @submit.prevent="submit" @keydown.esc.stop.prevent="emit('close')">
    <div class="kinds" role="radiogroup" aria-label="Link to">
      <label v-for="[value, name] in KINDS" :key="value" :class="{ on: kind === value }">
        <input v-model="kind" type="radio" name="link-kind" :value="value" class="visually-hidden" />{{ name }}
      </label>
    </div>
    <p v-if="existing && kind !== 'web' && current" class="current">Leads to <strong>{{ current }}</strong></p>
    <div class="target">
      <template v-if="kind === 'web'">
        <label class="cds--label" for="lp-url">Address</label>
        <input id="lp-url" v-model="url" class="cds--text-input" placeholder="https://…" autocomplete="off" spellcheck="false" />
      </template>
      <template v-else>
        <label class="cds--label" for="lp-find">{{ kind === 'entry' ? 'Word or meaning' : 'Article' }}</label>
        <AppCombobox
          id="lp-find"
          :key="kind"
          :model-value="existing ? '' : text"
          :search="kind === 'entry' ? findEntries : findArticles"
          clear-on-pick
          :placeholder="existing ? 'Type to choose another…' : 'Type to search…'"
          @pick="pick"
        />
      </template>
    </div>
    <div>
      <label class="cds--label" for="lp-text">Text shown</label>
      <input id="lp-text" v-model="text" class="cds--text-input" :placeholder="kind === 'web' ? 'the address' : kind === 'entry' ? 'the word itself' : 'the article’s title'" autocomplete="off" spellcheck="false" />
    </div>
    <p v-if="problem" class="problem" role="alert">{{ problem }}</p>
    <div class="popup-buttons">
      <button v-if="existing || kind === 'web'" type="submit" class="cds--btn cds--btn--primary cds--btn--sm">{{ existing ? 'Update' : 'Insert' }}</button>
      <button v-if="existing" type="button" class="cds--btn cds--btn--ghost cds--btn--sm" @click="emit('remove')">Remove link</button>
      <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm" @click="emit('close')">Cancel</button>
      <a v-if="existing" :href="href" target="_blank" rel="noopener noreferrer" class="open">Open<CdsIcon name="Launch" /></a>
    </div>
  </form>
</template>
