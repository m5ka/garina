import { createRouter, createWebHistory } from 'vue-router'
import HomeView from './views/HomeView.vue'
import LexiconView from './views/LexiconView.vue'
import { store, loadSession } from './lib/store.js'
import { FILTER_PARAMS } from './lib/columns.js'
import { SECTIONS, articleRoute } from './lib/sections.js'
import { setTitle } from './lib/title.js'

const editorOnly = async (to) => {
  if (!store.session.editor) await loadSession()
  if (!store.session.editor) {
    store.signInOpen = true
    if (to.name === 'about-edit' || to.name === 'grammar-edit') return { name: to.name.replace('-edit', '') }
    if (to.name === 'works-edit') return { name: 'works-item', params: { slug: to.params.slug } }
    if (to.name === 'works-new') return { name: 'works' }
    if (to.name === 'authors-edit') return { name: 'authors-item', params: { slug: to.params.slug } }
    if (to.name === 'authors-new') return { name: 'authors' }
    if (to.name === 'variety-edit') return { name: 'variety', params: { slug: to.params.slug } }
    if (to.name === 'variety-new') return { name: 'about' }
    if (to.meta.section) return to.params.slug ? articleRoute(to.params, to.meta.section) : { name: to.meta.section }
    return to.params.id ? { name: 'entry', params: { id: to.params.id } } : { name: 'lexicon' }
  }
}

// A section with articles (see lib/sections.js): wiki, wiki-all, wiki-article …, and the same for culture.
// The first ones are not addresses an article can have: see RESERVED_SLUGS in backend/wiki/text.py
const sectionRoutes = ({ key, name }) => [
  { path: `/${key}`, name: key, component: () => import('./views/WikiHome.vue'), meta: { title: name } },
  { path: `/${key}/all`, name: `${key}-all`, component: () => import('./views/WikiList.vue') },
  { path: `/${key}/category/:name`, name: `${key}-category`, component: () => import('./views/WikiList.vue') },
  { path: `/${key}/new`, name: `${key}-new`, component: () => import('./views/WikiEditor.vue'), beforeEnter: editorOnly },
  { path: `/${key}/:slug`, name: `${key}-article`, component: () => import('./views/WikiArticle.vue') },
  { path: `/${key}/:slug/edit`, name: `${key}-edit`, component: () => import('./views/WikiEditor.vue'), beforeEnter: editorOnly },
].map((route) => ({ ...route, meta: { ...route.meta, section: key } }))

// Going back to a page returns to where it was scrolled, once it has loaded enough to be that long.
function whenTallEnough(position) {
  const start = Date.now()
  return new Promise((resolve) => {
    const check = () => {
      if (document.documentElement.scrollHeight >= position.top + window.innerHeight || Date.now() - start > 1500) resolve(position)
      else setTimeout(check, 30)
    }
    check()
  })
}
const LIST_PARAMS = new Set(['q', 'sort', 'kind', ...FILTER_PARAMS])
const LIST_ROUTES = ['lexicon', 'entry', 'edit', 'new']

export const router = createRouter({
  history: createWebHistory(),
  scrollBehavior(to, from, saved) {
    // entries open over the word list, which stays as it is
    if (LIST_ROUTES.includes(to.name) && LIST_ROUTES.includes(from.name)) return false
    if (saved) return whenTallEnough(saved)
    if (to.path === from.path) {
      const heading = to.hash && document.getElementById(decodeURIComponent(to.hash.slice(1)))
      // below the site's header, and the contents where they are a bar
      return heading ? { el: heading, top: (parseFloat(getComputedStyle(heading).scrollMarginTop) || 68) + 8 } : false
    }
    return { top: 0 }
  },
  routes: [
    {
      // the word list was here once: links to it with a search or filters still lead to it
      path: '/', name: 'home', component: HomeView,
      beforeEnter: (to) => (Object.keys(to.query).some((k) => LIST_PARAMS.has(k)) ? { name: 'lexicon', query: to.query, replace: true } : true),
    },
    { path: '/dictionary', name: 'lexicon', component: LexiconView },
    { path: '/entry/:id(\\d+)', name: 'entry', component: LexiconView },
    {
      // the editor opens in the entry's dialog, so the list keeps its place
      path: '/entry/:id(\\d+)/edit', name: 'edit', component: LexiconView, beforeEnter: editorOnly,
    },
    { path: '/new', name: 'new', component: LexiconView, beforeEnter: editorOnly, meta: { title: 'New entry' } },
    { path: '/tags', name: 'tags', component: () => import('./views/TagsView.vue'), beforeEnter: editorOnly, meta: { title: 'Topics & labels' } },
    { path: '/pictures', name: 'pictures', component: () => import('./views/PicturesView.vue'), beforeEnter: editorOnly, meta: { title: 'Pictures' } },
    { path: '/roots', name: 'roots', component: () => import('./views/RootsView.vue'), beforeEnter: editorOnly, meta: { title: 'Roots' } },
    { path: '/word-of-the-day', name: 'word-days', component: () => import('./views/WordDaysView.vue'), beforeEnter: editorOnly, meta: { title: 'Word of the day' } },
    { path: '/languages', name: 'languages', component: () => import('./views/LanguagesView.vue'), beforeEnter: editorOnly, meta: { title: 'Languages' } },
    ...Object.values(SECTIONS).flatMap(sectionRoutes),
    // “new” is not an address a variety can have: see RESERVED_SLUGS in backend/dictionary/varieties.py
    { path: '/variety/new', name: 'variety-new', component: () => import('./views/VarietyEditor.vue'), beforeEnter: editorOnly },
    { path: '/variety/:slug', name: 'variety', component: () => import('./views/VarietyView.vue') },
    { path: '/variety/:slug/edit', name: 'variety-edit', component: () => import('./views/VarietyEditor.vue'), beforeEnter: editorOnly },
    { path: '/about', name: 'about', component: () => import('./views/AboutView.vue') },
    { path: '/about/edit', name: 'about-edit', component: () => import('./views/PageEditor.vue'), props: { slug: 'about' }, beforeEnter: editorOnly },
    { path: '/grammar', name: 'grammar', component: () => import('./views/GrammarView.vue') },
    { path: '/grammar/edit', name: 'grammar-edit', component: () => import('./views/PageEditor.vue'), props: { slug: 'grammar' }, beforeEnter: editorOnly },
    // “new” is not an address a work can have: see RESERVED_SLUGS in backend/library/services.py
    { path: '/works', name: 'works', component: () => import('./views/WorksView.vue'), meta: { title: 'Works' } },
    { path: '/works/new', name: 'works-new', component: () => import('./views/WorkEditor.vue'), beforeEnter: editorOnly },
    { path: '/works/:slug', name: 'works-item', component: () => import('./views/WorkView.vue') },
    { path: '/works/:slug/edit', name: 'works-edit', component: () => import('./views/WorkEditor.vue'), beforeEnter: editorOnly },
    // those who wrote or translated them; “new” again is not an address one can have
    { path: '/authors', name: 'authors', component: () => import('./views/AuthorsView.vue') },
    { path: '/authors/new', name: 'authors-new', component: () => import('./views/AuthorEditor.vue'), beforeEnter: editorOnly },
    { path: '/authors/:slug', name: 'authors-item', component: () => import('./views/AuthorView.vue') },
    { path: '/authors/:slug/edit', name: 'authors-edit', component: () => import('./views/AuthorEditor.vue'), beforeEnter: editorOnly },
    // addresses of the project's former site
    { path: '/history', redirect: '/about' },
    { path: '/glates', redirect: { path: '/about', hash: '#h-glates' } },
    { path: '/about-the-project', redirect: { path: '/about', hash: '#h-the-project' } },
    { path: '/language', redirect: '/grammar' },
    { path: '/a-christmas-carol', redirect: '/works/a-christmas-carol' },
    // everything else
    { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('./views/NotFoundView.vue'), meta: { title: 'Page not found' } },
  ],
})

// The word list's filters, sort and search live in the query (?q=…&period=…), which is shown
// with an entry too (/entry/12?period=neo). Links between entries (derived terms, synonyms,
// etymology links …) and coming back from the editor keep them: a link to an entry without a
// query gets the list's current one. Changing or clearing the filters while an entry or the
// editor is open (same page, other query) is left as it is.
const hasQuery = (q) => Object.keys(q || {}).length > 0
// kept for this tab, so a reload in the editor does not lose it either
const remembered = () => {
  try { return JSON.parse(sessionStorage.getItem('garina:list-query')) || {} } catch { return {} }
}
let listQuery = remembered()
router.beforeEach((to, from) => {
  // the editor (in a dialog over the list) keeps the list as it is; a new affix adds kind=affix to it
  if ((to.name === 'edit' || to.name === 'new') && !to.redirectedFrom) {
    // the list's filters were changed or cleared with the editor open
    if (from.name === to.name && from.params.id === to.params.id) return
    const base = LIST_ROUTES.includes(from.name) ? from.query : listQuery
    const merged = { ...base, ...to.query }
    if (Object.keys(merged).some((k) => !(k in to.query))) return { name: to.name, params: to.params, hash: to.hash, query: merged }
    return
  }
  if (hasQuery(to.query)) return
  let carried = null
  if (to.name === 'entry') {
    if (from.name === 'entry' && from.params.id === to.params.id) return
    carried = LIST_ROUTES.includes(from.name) ? from.query : listQuery
  } else if (to.name === 'lexicon' && (from.name === 'new' || from.name === 'edit')) {
    carried = from.query // cancelling a new entry, or deleting one
  }
  if (hasQuery(carried)) return { name: to.name, params: to.params, hash: to.hash, query: carried }
})

// Pages with a fixed title set it here. The word list, entries and the editor set their own
// (they depend on the sheet, the search or the entry), so nothing stale is left behind.
router.afterEach((to) => {
  if (to.name === 'lexicon' || to.name === 'entry' || to.name === 'edit') {
    listQuery = to.query
    try { sessionStorage.setItem('garina:list-query', JSON.stringify(listQuery)) } catch { /* private mode */ }
  }
  if (to.meta.title) setTitle(to.meta.title)
})
