// An encyclopedia article's Markdown → HTML, its table of contents and its pictures. The result is not
// safe to show yet: renderArticle in markdown.js sanitises it. HTML written in an article is
// shown as text (except <sup>, <sub> and <br>), so every other tag and class comes from here.
import { Marked } from 'marked'
import { infoboxStart, readInfobox } from './infobox.js'
import { interlinear } from './interlinear.js'
import { pictureId, pictureMarkdown } from './mdlink.js'
import { scripts, withoutMarks } from './scripts.js'
import { slugify } from './slug.js'
import { tableHtml } from './table.js'

const escape = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
const escapeHtml = (s) => s.replace(/<!--[\s\S]*?-->/g, '')
  .split(/(<\/?(?:sup|sub|br)\s*\/?>)/i).map((part, i) => (i % 2 ? part : escape(part))).join('')
const PLACES = new Set(['left', 'wide'])

/** (token) => changes what it says if it is a link to an entry, also in bold and the like. For
 * marked's walkTokens. */
export const respellLinks = (entryText) => (token) => {
  const id = token.type === 'link' && /^\/entry\/(\d+)/.exec(token.href)?.[1]
  if (!id) return
  const walk = (tokens) => tokens.forEach((t) => {
    if (t.tokens?.length) walk(t.tokens)
    else if (t.type === 'text') t.text = entryText(t.text, id)
  })
  walk(token.tokens)
}

/** Headings with their depth and number (1, 1.1, 1.2, 2 …), whatever levels were skipped. */
function numbered(headings) {
  const levels = []
  const counts = []
  return headings.map((h) => {
    while (levels.length && levels.at(-1) >= h.level) levels.pop()
    levels.push(h.level)
    const depth = levels.length
    counts.length = Math.min(counts.length, depth)
    counts[depth - 1] = (counts[depth - 1] || 0) + 1
    return { id: h.id, text: h.text, depth, number: counts.slice(0, depth).join('.') }
  })
}

/**
 * pictures: the library pictures by id. A picture not among them is left out, or with
 * `showMissing` (the editor's preview) marked. title: the article's, for an infobox without a heading.
 * entryText: (text, entry id) => what a link to an entry says, for showing its word in another spelling.
 * idPrefix: what the headings' ids begin with, for a second text on the same page.
 * lines: note in each block's data-line the line of the text it begins on (from 0), for scrolling to it.
 * → { html, toc: [{ id, text, depth, number }], pictures: [shown, in order] }
 */
export function articleHtml(text, { pictures = {}, showMissing = false, title: articleTitle = '', entryText = null, idPrefix = 'h-', lines = false } = {}) {
  const headings = []
  const ids = new Set()
  const shown = []
  const isPicture = (t) => t.type === 'image' && pictureId(t.href)
  const isBlank = (t) => t.type === 'br' || (t.type === 'text' && !t.text.trim())

  let inInfobox = false // where a picture among the words is a small one

  /** The picture itself, which opens large. */
  function pictureLink(p, alt, { wide = false, cls = '' } = {}) {
    const caption = alt || p.description || ''
    const index = shown.push({ ...p, caption, translation: alt ? '' : p.translation || '' }) - 1
    return `<a href="${escape(p.url)}"${cls ? ` class="${cls}"` : ''} data-index="${index}" title="Open the picture">`
      + `<img src="${escape(wide ? p.url : p.thumb)}" width="${wide ? p.width : p.thumb_width}" height="${wide ? p.height : p.thumb_height}" alt="${escape(withoutMarks(caption || p.title || 'Picture'))}" loading="lazy"></a>`
  }
  /** The picture with its caption: its own here, or else the library's. */
  function figure(parser, { href, text: alt, tokens }, place) {
    const id = pictureId(href)
    const p = pictures[id]
    if (!p) return showMissing ? `<figure class="wiki-picture missing ${place}"><figcaption>Picture ${id} is not in the library.</figcaption></figure>` : ''
    const translation = alt ? '' : p.translation || ''
    const caption = alt ? parser.parseInline(tokens) : inline(p.description || '')
    return `<figure class="wiki-picture ${place}">${pictureLink(p, alt, { wide: place === 'wide' })}`
      + (caption ? `<figcaption>${caption}${translation ? `<span class="translation">${inline(translation)}</span>` : ''}</figcaption>` : '')
      + '</figure>'
  }

  // a table, as it is one: its heading the caption, each label the header of its row
  const infobox = {
    name: 'infobox',
    level: 'block',
    start: infoboxStart,
    tokenizer(src) {
      const box = readInfobox(src)
      if (!box) return undefined
      const read = (s) => this.lexer.inlineTokens(s)
      return {
        type: 'infobox',
        raw: box.raw,
        title: box.title ? read(box.title) : null,
        rows: box.rows.map((r) => ({
          type: r.type,
          label: r.type === 'property' ? read(r.label) : null,
          words: r.type === 'property' ? read(r.value) : r.type === 'pictures' ? null : read(r.text),
          pictures: r.type === 'pictures' ? r.pictures.map((p) => read(pictureMarkdown(p.id, p.caption))[0]) : null,
        })),
      }
    },
    renderer({ title, rows }) {
      inInfobox = true
      const words = (tokens) => this.parser.parseInline(tokens)
      const heading = title ? words(title) : escape(articleTitle)
      const html = rows.map((r) => {
        if (r.type === 'property') return `<tr><th scope="row">${words(r.label)}</th><td>${words(r.words)}</td></tr>`
        if (r.type === 'heading') return `<tr><th colspan="2" scope="colgroup" class="infobox-heading">${words(r.words)}</th></tr>`
        if (r.type === 'text') return `<tr><td colspan="2">${words(r.words)}</td></tr>`
        const figures = r.pictures.map((t) => figure(this.parser, t, 'boxed')).join('')
        return figures && `<tr><td colspan="2"><div class="infobox-pictures">${figures}</div></td></tr>`
      }).join('')
      inInfobox = false
      return `<aside class="infobox"><table>${heading ? `<caption>${heading}</caption>` : ''}<tbody>${html}</tbody></table></aside>\n`
    },
  }

  const renderer = {
    heading({ tokens, depth }) {
      const level = Math.max(2, depth) // the title is the page's h1
      const words = (list) => this.parser.parseInline(list, this.parser.textRenderer).replace(/<[^>]*>/g, '')
        .replace(/&(amp|lt|gt|quot|#39);/g, (_, e) => ({ amp: '&', lt: '<', gt: '>', quot: '"', '#39': "'" })[e]).trim()
      const plain = words(tokens) // (its address stays the same in every spelling)
      // “h-”: so that no heading takes a name the page itself uses (#app, #main)
      const base = `${idPrefix}${slugify(plain) || 'section'}`
      let id = base
      for (let n = 2; ids.has(id); n++) id = `${base}-${n}`
      ids.add(id)
      const html = this.parser.parseInline(tokens) // (respells the links to entries: see link)
      headings.push({ id, text: words(tokens), level })
      return `<h${level} id="${id}">${html}</h${level}>\n`
    },
    // pictures stand before the paragraph they are written in, which flows around them
    paragraph({ tokens }) {
      const rest = tokens.filter((t) => !isPicture(t))
      while (rest.length && isBlank(rest[0])) rest.shift()
      while (rest.length && isBlank(rest.at(-1))) rest.pop()
      const figures = tokens.filter(isPicture).map((t) => this.image(t)).join('')
      return figures + (rest.length ? `<p>${this.parser.parseInline(rest)}</p>\n` : '')
    },
    image(token) {
      const id = pictureId(token.href)
      if (!id) return /^https?:/i.test(token.href) ? `<a href="${escape(token.href)}">${escape(token.text || token.href)}</a>` : escape(token.text)
      if (inInfobox) return pictures[id] ? pictureLink(pictures[id], token.text, { cls: 'infobox-icon' }) : ''
      return figure(this.parser, token, PLACES.has(token.title) ? token.title : 'right')
    },
    link(token) {
      const { href, title, tokens } = token
      if (entryText) respellLinks(entryText)(token)
      // “[above](#early-history)” leads to that heading
      const to = href.startsWith('#') ? `#${idPrefix}${slugify(decode(href.slice(1)).replace(/^h-/, ''))}` : encode(href)
      const entry = /^\/entry\/\d+/.test(href) ? ' class="entry-link"' : ''
      return `<a href="${escape(to)}"${entry}${title ? ` title="${escape(title)}"` : ''}>${this.parser.parseInline(tokens)}</a>`
    },
    table(token) {
      return tableHtml(token, (tokens) => this.parser.parseInline(tokens))
    },
    html({ text: raw }) {
      return escapeHtml(raw)
    },
  }
  const marked = new Marked({ breaks: true, gfm: true, renderer, extensions: [infobox, ...interlinear, ...scripts] })
  const inline = (s) => new Marked({ gfm: true, renderer: { html: renderer.html, image: () => '' }, extensions: scripts }).parseInline(s)
  let html = ''
  if (lines) {
    let line = 0
    for (const token of marked.lexer(text || '')) {
      const block = marked.parser([token])
      // (a paragraph's pictures stand before it, and may float elsewhere)
      const tag = token.type === 'paragraph' && block.includes('<p>') ? '<p' : /^<\w+/.exec(block)?.[0]
      html += tag ? block.replace(tag, `${tag} data-line="${line}"`) : block
      line += token.raw.split('\n').length - 1
    }
  } else html = marked.parse(text || '')
  return { html, toc: numbered(headings), pictures: shown }
}

function decode(s) {
  try { return decodeURIComponent(s) } catch { return s }
}
function encode(s) {
  try { return encodeURI(s).replace(/%25/g, '%') } catch { return s }
}
