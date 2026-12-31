// Synonyms in the entry editor: `form.synonyms` are words linked one by one; `form.synonym_groups`
// are groups of words that all share a meaning, this entry among them. A word in one of its
// groups needs no link of its own.
let seq = 0

/** A gloss without what doesn't count when comparing: case, spacing, a final full stop (as on the server). */
export const glossKey = (text) => (text || '').normalize('NFC').toLowerCase()
  .replace(/\s+/g, ' ').replace(/\s*,\s*/g, ', ').trim().replace(/[.;]+$/, '').trim()

/** A group in the form. `added`: ids of the words added here, which can be taken out again;
 * `pairs`: synonyms it took the place of, put back when the entry leaves it. */
export const groupToForm = (group) => ({
  _key: `s${++seq}`, id: group.id ?? null, meaning: group.meaning || '', entries: [...group.entries], added: [], pairs: [],
})

const isCovered = (form, link) => form.synonym_groups.some((g) => g.entries.some((e) => e.id === link.id))

/** Link a word by itself, unless it is a synonym already. → whether it was added */
export function addSynonym(form, link) {
  if (isCovered(form, link) || form.synonyms.some((l) => l.id === link.id)) return false
  form.synonyms.push(link)
  return true
}

/** Drop the single links to words in the group (homonyms aren't made synonyms by a group). */
function absorb(form, group) {
  const inGroup = new Set(group.entries.map((e) => e.id))
  const covered = form.synonyms.filter((l) => inGroup.has(l.id) && l.headword !== form.headword)
  group.pairs.push(...covered)
  form.synonyms = form.synonyms.filter((l) => !covered.includes(l))
}

/** Join a group there is. → whether it was joined */
export function joinGroup(form, found, ownId = null) {
  if (form.synonym_groups.some((g) => g.id === found.id)) return false
  const group = groupToForm({ ...found, entries: found.entries.filter((e) => e.id !== ownId) })
  form.synonym_groups.push(group)
  absorb(form, group)
  return true
}

/** Make a new group of this entry and some of its synonyms. */
export function makeGroup(form, links, meaning) {
  const group = groupToForm({ meaning, entries: links })
  group.added = links.map((l) => l.id)
  form.synonym_groups.push(group)
  absorb(form, group)
}

export function addToGroup(form, group, link) {
  if (group.entries.some((e) => e.id === link.id)) return
  group.entries.push(link)
  group.added.push(link.id)
  absorb(form, group)
}

/** Take this entry out of a group; a new group is taken apart. */
export function leaveGroup(form, group) {
  form.synonym_groups = form.synonym_groups.filter((g) => g._key !== group._key)
  for (const link of group.id ? group.pairs : group.entries) addSynonym(form, link)
}

/** Take out a word added here. */
export function removeFromGroup(form, group, link) {
  group.entries = group.entries.filter((e) => e.id !== link.id)
  group.added = group.added.filter((id) => id !== link.id)
  const pair = group.pairs.find((l) => l.id === link.id)
  group.pairs = group.pairs.filter((l) => l.id !== link.id)
  if (!group.entries.length) form.synonym_groups = form.synonym_groups.filter((g) => g._key !== group._key)
  if (pair) addSynonym(form, pair)
}

/** The first of these glosses that all the words show as theirs, or most of them do. */
export function sharedMeaning(links, texts) {
  let best = ''
  let most = 0
  for (const text of texts) {
    const key = glossKey(text)
    // the gloss of a link may start with an emoji
    const n = key ? links.filter((l) => glossKey(l.gloss) === key || glossKey(l.gloss).endsWith(` ${key}`)).length : 0
    if (n > most) [best, most] = [text, n]
  }
  return best.trim().replace(/[.;]+$/, '').slice(0, 200)
}

/** Search results as options: the groups, then (`divided` from them) the words. A group's label
 * starts with the word that was found in it. */
export function synonymOptions(found, form, ownId, label = (l) => l.headword) {
  const joined = new Set(form.synonym_groups.map((g) => g.id))
  const groups = []
  for (const group of found.groups) {
    if (joined.has(group.id)) continue
    const others = group.entries.filter((e) => e.id !== ownId)
    if (!others.length) continue
    const first = found.entries.map((f) => others.find((e) => e.id === f.id)).find(Boolean) || others[0]
    const names = [first, ...others.filter((e) => e !== first)].map(label)
    const shown = names.length > 4 ? [...names.slice(0, 4), `${names.length - 4} more`] : names
    groups.push({ value: `group:${group.id}`, label: shown.join(', '), hint: group.meaning ? `group: ${group.meaning}` : 'group', serif: true, group })
  }
  const words = found.entries
    .filter((e) => e.id !== ownId && !isCovered(form, e) && !form.synonyms.some((l) => l.id === e.id))
    .map((entry) => ({ value: entry.id, label: label(entry), hint: entry.gloss, serif: true, entry }))
  if (groups.length && words.length) words[0].divided = true
  return [...groups, ...words]
}
