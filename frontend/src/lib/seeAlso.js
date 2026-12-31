// Links under “See also” in the entry editor: an address, or just the title of a page on Wikipedia
// or Wiktionary.
export const WIKIS = {
  wikipedia: { name: 'Wikipedia', base: 'https://en.wikipedia.org/wiki/', address: /^(https?:\/\/)?[\w-]+(\.m)?\.wikipedia\.org\/\S*$/i },
  wiktionary: { name: 'Wiktionary', base: 'https://en.wiktionary.org/wiki/', address: /^(https?:\/\/)?[\w-]+(\.m)?\.wiktionary\.org\/\S*$/i },
}

/** The address in a text (“example.org/page” is one too), or ''. */
export function asUrl(text) {
  const t = text.trim()
  if (/^https?:\/\/\S+$/i.test(t)) return t
  return /^[\w-]+(\.[\w-]+)+(\/\S*)?$/.test(t) ? `https://${t}` : ''
}

function pageTitle(address) {
  const page = address.match(/\/wiki\/([^?#]+)/)?.[1] ?? ''
  try {
    return decodeURIComponent(page)
  } catch {
    return page
  }
}

/** A page on one of the WIKIS, by its title (“Zeus”, “fenestra#Latin”) or its address: { url, label },
 * or null for no text. */
export function wikiPage(wiki, text) {
  const { base, address } = WIKIS[wiki]
  const t = text.trim().replace(/\s+/g, ' ')
  if (!t) return null
  const pasted = address.test(t)
  const url = pasted ? t.replace(/^(?!https?:)/i, 'https://') : base + encodeURI(t.replace(/ /g, '_')).replace(/\?/g, '%3F')
  const title = pasted ? pageTitle(t) : t.replace(/(.)#.*$/, '$1')
  return { url, label: title.replace(/_/g, ' ').slice(0, 200) }
}
