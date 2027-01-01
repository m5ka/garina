// The sections of the site with articles: the encyclopedia, in Oderian, and Culture, in English. A
// section's key is its address (/wiki, /culture), also in the API, and what its routes are called
// (wiki, wiki-article, wiki-edit …; see router.js). The views Wiki….vue show either.
import { api } from './api.js'

export const SECTIONS = {
  // oderian: its articles are written in Oderian, so their words can be looked up (WordLookup.vue)
  // translated: its articles have a translation of their title, and a page on the English Wikipedia
  wiki: { key: 'wiki', name: 'Encyclopedia', inText: 'the encyclopedia', article: 'encyclopedia article', translated: true, oderian: true },
  culture: { key: 'culture', name: 'Culture', inText: 'Culture', article: 'culture article', translated: false, oderian: false },
}

/** The route of an article → { name, params }. `section` can be left out where `article` says it. */
export const articleRoute = (article, section = article.section) => ({ name: `${section}-article`, params: { slug: article.slug } })

/** Articles with these words, of every section or only some, to choose one from. */
export async function findArticles(q, sections = Object.keys(SECTIONS)) {
  const pages = await Promise.all(sections.map((key) => api.get(`/${key}/articles`, { q, limit: 8 })))
  return pages.flatMap((page) => page.items)
}
/** What tells an article from others in a list to choose from */
export const articleHint = (a) => [SECTIONS[a.section].name, a.excerpt.slice(0, 80)].filter(Boolean).join(' · ')
