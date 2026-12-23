// Finding the linked entries in an etymology's text.

const unbracket = (s) => s.replace(/[[\]]/g, '')

/**
 * Where the linked entries are mentioned, by headword or by another form (“-as” for -nas; the
 * server spells the forms out as `forms`). A spelling that is one linked entry's headword goes
 * to that entry, even when it is also another's form.
 * → [{ start, end, link, form }]; form is true when the spelling isn't the entry's headword.
 */
export function entryMatches(text, links) {
  const byWord = new Map()
  for (const l of links) if (!byWord.has(l.headword)) byWord.set(l.headword, { link: l, form: false })
  for (const l of links) for (const f of l.forms || []) if (f && !byWord.has(f)) byWord.set(f, { link: l, form: true })
  if (!byWord.size) return []
  const words = [...byWord.keys()].sort((a, b) => b.length - a.length)
  // Letters in square brackets were left out of the derived word but belong to the linked one:
  // “w[i]- + jugatei” links wi-. So brackets may appear anywhere inside a linked word.
  const pattern = (w) => [...w].map((c) => `\\[?${c.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\]?`).join('')
  const re = new RegExp(`(?<![\\p{L}\\p{M}\\[\\]])(${words.map(pattern).join('|')})(?![\\p{L}\\p{M}\\[\\]])`, 'gu')
  return [...text.matchAll(re)]
    .filter((m) => byWord.has(unbracket(m[0])))
    .map((m) => ({ start: m.index, end: m.index + m[0].length, ...byWord.get(unbracket(m[0])) }))
}

/** The linked entries to list after the text: not linked in it, nor is their headword there. */
export function unmentionedLinks(text, links, matches) {
  const linked = new Set(matches.map((m) => m.link.id))
  return links.filter((l) => !linked.has(l.id) && !unbracket(text).includes(l.headword))
}
