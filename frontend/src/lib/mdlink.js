// Links and pictures as they are written in an article's Markdown: finding the one at the
// cursor, and writing them. (The editor's popups read and change these.)
//   [bāgs](/entry/12)   [the calendar](/wiki/calendar)   [feasts](/culture/feasts)   ![caption](picture:12 "left")
const LINK = /(!?)\[((?:\\.|[^[\]\\]|\[[^[\]]*\])*)\]\(\s*<?((?:[^\s()<>]|\([^\s()<>]*\))*)>?(?:\s+"([^"]*)")?\s*\)/g

const unescape = (s) => s.replace(/\\([\\[\]*_`])/g, '$1')
// brackets that would end the text early; its **bold** and *italics* are left to work
const escapeText = (s) => s.replace(/\\*[[\]]/g, (m) => (m.length % 2 ? `\\${m}` : m)).replace(/\s+/g, ' ').trim()

/** The link or picture around `column` of a line → { from, to, picture, text, href, title } */
export function linkAt(line, column) {
  for (const m of line.matchAll(LINK)) {
    const from = m.index
    const to = from + m[0].length
    if (column < from) return null
    if (column <= to) return { from, to, picture: !!m[1], text: m[2], href: m[3], title: m[4] || '' }
  }
  return null
}

/** What a link leads to → { kind: 'entry', id } | { kind: 'article', section, slug } | { kind: 'web', url } */
export function linkTarget(href) {
  const entry = /^\/entry\/(\d+)\/?$/.exec(href)
  if (entry) return { kind: 'entry', id: Number(entry[1]) }
  const article = /^\/(wiki|culture)\/([^/?#]+)\/?$/.exec(href)
  if (article) return { kind: 'article', section: article[1], slug: article[2] }
  return { kind: 'web', url: href }
}

export const pictureId = (href) => Number(/^picture:(\d+)$/.exec(href)?.[1]) || null

/** A web address as typed or pasted, ready for a link ('' if it is not one). */
export function webUrl(typed) {
  let url = String(typed ?? '').trim()
  if (/^[^\s/:]+\.[a-z]{2,}(\/\S*)?$/i.test(url)) url = `https://${url}`
  if (!/^(https?:\/\/[^\s]+|\/(?!\/)\S*|#\S+)$/i.test(url)) return ''
  return url.replace(/[()<>"]/g, (c) => `%${c.charCodeAt(0).toString(16).toUpperCase()}`)
}

export const linkMarkdown = (text, href) => `[${escapeText(text) || href}](${href})`

export const POSITIONS = [
  { value: '', label: 'Right, beside the text' },
  { value: 'left', label: 'Left, beside the text' },
  { value: 'wide', label: 'Wide, on its own' },
]
export function pictureMarkdown(id, caption = '', position = '') {
  return `![${escapeText(caption)}](picture:${id}${position ? ` "${position}"` : ''})`
}

export { unescape as plainLinkText }
