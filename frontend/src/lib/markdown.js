// Markdown (entry notes) → sanitised HTML. Links to other sites open in a new tab, without
// giving that page access to this one (noopener) or telling it where the visitor came from.
import { Marked, marked } from 'marked'
import DOMPurify from 'dompurify'
import { articleHtml, respellLinks } from './article.js'
import { scripts } from './scripts.js'
import { sentenceHtml } from './sentence.js'

DOMPurify.addHook('afterSanitizeAttributes', (node) => {
  if (node.tagName !== 'A' || !node.hasAttribute('href')) return
  let url
  try {
    url = new URL(node.getAttribute('href'), location.href)
  } catch {
    return
  }
  if (url.origin !== location.origin) {
    node.setAttribute('target', '_blank')
    node.setAttribute('rel', 'noopener noreferrer')
  }
})

// Only what Markdown itself produces: no styles, forms, images from other sites, or anything
// else an editor could use to restyle the page or imitate the sign-in form.
const ALLOWED = {
  ALLOWED_TAGS: [
    'p', 'br', 'strong', 'em', 'del', 'code', 'pre', 'blockquote', 'ul', 'ol', 'li', 'a',
    'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'hr', 'table', 'thead', 'tbody', 'tr', 'th', 'td', 'sup', 'sub',
  ],
  ALLOWED_ATTR: ['href', 'title', 'target', 'rel', 'start', 'align'],
  ALLOWED_URI_REGEXP: /^(?:https?:|mailto:|\/(?!\/)|#)/i,
  // DOMPurify holds every attribute it does not know to the pattern above: these are not addresses
  ADD_URI_SAFE_ATTR: ['start', 'align'],
}

// entryText: (text, entry id) => what a link to an entry says (see linkText in settings.js)
export function renderMarkdown(text, { entryText } = {}) {
  if (!text) return ''
  const walkTokens = entryText && respellLinks(entryText)
  return DOMPurify.sanitize(marked.parse(text, { breaks: true, walkTokens }), ALLOWED)
}

// One line of text with **bold**, *italics*, sub~script~ and super^script^ only (picture captions):
// nothing else. Shown in an element with the class inline-md.
const captions = new Marked({ extensions: scripts })
const INLINE = { ALLOWED_TAGS: ['strong', 'em', 'sub', 'sup'], ALLOWED_ATTR: [] }
export function renderInline(text) {
  return text ? DOMPurify.sanitize(captions.parseInline(text), INLINE) : ''
}

// An example sentence, a citation or its translation: **bold** and *italics* only (see sentence.js).
export function renderSentence(text) {
  return DOMPurify.sanitize(sentenceHtml(text), { ALLOWED_TAGS: ['strong', 'em'], ALLOWED_ATTR: [] })
}

// Wiki articles, pages and works: also pictures of the library, infoboxes, merged cells, and headings to link to. Raw HTML never gets this
// far (articleHtml shows it as text), so the classes and ids are only ever its own.
const ARTICLE = {
  ...ALLOWED,
  ALLOWED_TAGS: [...ALLOWED.ALLOWED_TAGS, 'figure', 'figcaption', 'img', 'span', 'aside', 'caption', 'div'],
  ALLOWED_ATTR: [...ALLOWED.ALLOWED_ATTR, 'class', 'id', 'src', 'alt', 'width', 'height', 'loading', 'data-index', 'data-line', 'colspan', 'rowspan', 'scope'],
  ADD_URI_SAFE_ATTR: [...ALLOWED.ADD_URI_SAFE_ATTR, 'width', 'height', 'loading', 'colspan', 'rowspan', 'scope'],
}
/** → { html, toc, pictures }: see articleHtml */
export function renderArticle(text, options) {
  const article = articleHtml(text, options)
  return { ...article, html: DOMPurify.sanitize(article.html, ARTICLE) }
}
