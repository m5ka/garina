// The visitor's settings, kept in this browser (localStorage).
import { computed, reactive, watch } from 'vue'
import { ORTHOGRAPHIES, REFLEXES, respell, respellForms, respellWords } from './oderian.js'
import { toRasnas } from './rasnas.js'

const KEY = 'garina-settings'
const CHOICES = { theme: ['light', 'dark'], orthography: ORTHOGRAPHIES, reflex: REFLEXES, listView: ['modern', 'spreadsheet'] } // the first is the default

function read() {
  let saved = {}
  try {
    // (the theme was once kept by itself)
    saved = { theme: localStorage.getItem('garina-theme'), ...JSON.parse(localStorage.getItem(KEY) || '{}') }
  } catch { /* storage blocked or damaged: the defaults */ }
  if (saved.theme === 'g100') saved.theme = 'dark' // as it was called before
  return Object.fromEntries(Object.entries(CHOICES).map(([k, all]) => [k, all.includes(saved[k]) ? saved[k] : all[0]]))
}

export const settings = reactive(read())

watch(settings, () => {
  document.documentElement.dataset.theme = settings.theme
  try {
    localStorage.setItem(KEY, JSON.stringify(settings))
    localStorage.removeItem('garina-theme')
  } catch { /* not kept, but used until the page is closed */ }
}, { immediate: true, flush: 'sync' })
// changed in another tab
globalThis.addEventListener?.('storage', (e) => { if (e.key === KEY) Object.assign(settings, read()) })

/** Whether words look different from how they are stored (searches then allow for it). */
export const respelled = computed(() => settings.orthography !== 'classical' || settings.reflex !== 'f')

/** Oderian text as it is shown. Only for showing: never for what is saved or compared. */
export const oderian = (text) => respell(text, settings)
export const oderianForms = (text) => respellForms(text, settings)
/** A caption is Oderian when it comes with a translation. */
export const oderianCaption = (caption, translation) => (translation?.trim() ? oderian(caption) : caption)
/** For renderMarkdown and renderArticle: what links to entries say. words: { entry id: its spellings } */
export const linkText = (words) => (text, id) => respellWords(text, words?.[id], settings)
/** In the Etruscan alphabet, which has no medieval spelling. */
export const rasnas = (word) => toRasnas(respell(word, { reflex: settings.reflex }))
