import { createRouter, createWebHistory } from 'vue-router'
import LexiconView from './views/LexiconView.vue'
import { store, loadSession } from './lib/store.js'
import { setTitle } from './lib/title.js'

const editorOnly = async (to) => {
  if (!store.session.editor) await loadSession()
  if (!store.session.editor) {
    store.signInOpen = true
    return to.params.id ? { name: 'entry', params: { id: to.params.id } } : { name: 'lexicon' }
  }
}

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'lexicon', component: LexiconView },
    { path: '/entry/:id(\\d+)', name: 'entry', component: LexiconView },
    {
      path: '/entry/:id(\\d+)/edit', name: 'edit',
      component: () => import('./views/EntryEditor.vue'), beforeEnter: editorOnly,
    },
    { path: '/new', name: 'new', component: () => import('./views/EntryEditor.vue'), beforeEnter: editorOnly, meta: { title: 'New entry' } },
    { path: '/tags', name: 'tags', component: () => import('./views/TagsView.vue'), beforeEnter: editorOnly, meta: { title: 'Tags & labels' } },
    { path: '/roots', name: 'roots', component: () => import('./views/RootsView.vue'), beforeEnter: editorOnly, meta: { title: 'Roots' } },
    { path: '/languages', name: 'languages', component: () => import('./views/LanguagesView.vue'), beforeEnter: editorOnly, meta: { title: 'Languages' } },
    { path: '/about', name: 'about', component: () => import('./views/AboutView.vue'), meta: { title: 'About' } },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

// The word list's filters, sort and search live in the query (?q=…&period=…), which is shown
// with an entry too (/entry/12?period=neo). Links between entries (derived terms, synonyms,
// etymology links …) and coming back from the editor keep them: a link to an entry without a
// query gets the list's current one. Clearing the filters while an entry is open (same entry,
// empty query) is left as it is.
const hasQuery = (q) => Object.keys(q || {}).length > 0
// kept for this tab, so a reload in the editor does not lose it either
const remembered = () => {
  try { return JSON.parse(sessionStorage.getItem('garina:list-query')) || {} } catch { return {} }
}
let listQuery = remembered()
router.beforeEach((to, from) => {
  if (hasQuery(to.query)) return
  let carried = null
  if (to.name === 'entry') {
    if (from.name === 'entry' && from.params.id === to.params.id) return
    carried = from.name === 'entry' || from.name === 'lexicon' ? from.query : listQuery
  } else if (to.name === 'lexicon' && from.name === 'new') {
    carried = listQuery // cancelling a new entry
  }
  if (hasQuery(carried)) return { name: to.name, params: to.params, hash: to.hash, query: carried }
})

// Pages with a fixed title set it here. The word list, entries and the editor set their own
// (they depend on the sheet, the search or the entry), so nothing stale is left behind.
router.afterEach((to) => {
  if (to.name === 'lexicon' || to.name === 'entry') {
    listQuery = to.query
    try { sessionStorage.setItem('garina:list-query', JSON.stringify(listQuery)) } catch { /* private mode */ }
  }
  if (to.meta.title) setTitle(to.meta.title)
})
