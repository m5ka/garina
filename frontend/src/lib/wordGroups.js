// Synonyms and words under “See also” in the entry editor. Both work the same way: some words are
// linked one by one, others by groups of words that are all linked to each other, this entry among
// them. A word in one of its groups needs no link of its own. A group can be turned from the one
// into the other.
import { sentenceText } from './sentence.js'

let seq = 0

/** Where the form has the words and the groups of each relation. */
export const RELATIONS = {
  synonym: { words: 'synonyms', groups: 'synonym_groups' },
  see_also: { words: 'see_also_entries', groups: 'see_also_groups' },
}
export const otherRelation = (relation) => (relation === 'synonym' ? 'see_also' : 'synonym')

/** A gloss without what doesn't count when comparing: case, spacing, a final full stop (as on the server). */
export const glossKey = (text) => sentenceText(text).normalize('NFC').toLowerCase()
  .replace(/\s+/g, ' ').replace(/\s*,\s*/g, ', ').trim().replace(/[.;]+$/, '').trim()

/** A group in the form. `added`: ids of the words added here, which can be taken out again;
 * `pairs`: single links it took the place of, put back when the entry leaves it. */
export const groupToForm = (group) => ({
  _key: `s${++seq}`, id: group.id ?? null, meaning: group.meaning || '', entries: [...group.entries], added: [], pairs: [],
})

/** Whether a word is linked already, by itself or by a group. */
export const isLinked = (form, relation, link) => isCovered(form, relation, link)
  || form[RELATIONS[relation].words].some((l) => l.id === link.id)
const isCovered = (form, relation, link) => form[RELATIONS[relation].groups].some((g) => g.entries.some((e) => e.id === link.id))

/** Link a word by itself, unless it is linked already. → whether it was added */
export function addWord(form, relation, link) {
  if (isLinked(form, relation, link)) return false
  form[RELATIONS[relation].words].push(link)
  return true
}

/** Drop the single links to words in the group (homonyms aren't linked by a group). */
function absorb(form, relation, group) {
  const { words } = RELATIONS[relation]
  const inGroup = new Set(group.entries.map((e) => e.id))
  const covered = form[words].filter((l) => inGroup.has(l.id) && l.headword !== form.headword)
  group.pairs.push(...covered)
  form[words] = form[words].filter((l) => !covered.includes(l))
}

/** The ids of the groups the entry is in, also of those just converted to the other relation. */
const joinedIds = (form) => new Set(Object.values(RELATIONS).flatMap(({ groups }) => form[groups].map((g) => g.id)))

/** Join a group there is. → whether it was joined */
export function joinGroup(form, relation, found, ownId = null) {
  if (joinedIds(form).has(found.id)) return false
  const group = groupToForm({ ...found, entries: found.entries.filter((e) => e.id !== ownId) })
  form[RELATIONS[relation].groups].push(group)
  absorb(form, relation, group)
  return true
}

/** Make a new group of this entry and some of the words linked one by one. */
export function makeGroup(form, relation, links, meaning) {
  const group = groupToForm({ meaning, entries: links })
  group.added = links.map((l) => l.id)
  form[RELATIONS[relation].groups].push(group)
  absorb(form, relation, group)
}

/** Turn a group into one of the other relation: synonyms into “See also”, or the other way round. */
export function convertGroup(form, relation, group) {
  const to = otherRelation(relation)
  dropGroup(form, relation, group)
  form[RELATIONS[to].groups].push(group)
  absorb(form, to, group)
}

export function addToGroup(form, relation, group, link) {
  if (group.entries.some((e) => e.id === link.id)) return
  group.entries.push(link)
  group.added.push(link.id)
  absorb(form, relation, group)
}

function dropGroup(form, relation, group) {
  const { groups } = RELATIONS[relation]
  form[groups] = form[groups].filter((g) => g._key !== group._key)
}

/** Take this entry out of a group; a new group is taken apart. */
export function leaveGroup(form, relation, group) {
  dropGroup(form, relation, group)
  for (const link of group.id ? group.pairs : group.entries) addWord(form, relation, link)
}

/** Take out a word added here. */
export function removeFromGroup(form, relation, group, link) {
  group.entries = group.entries.filter((e) => e.id !== link.id)
  group.added = group.added.filter((id) => id !== link.id)
  const pair = group.pairs.find((l) => l.id === link.id)
  group.pairs = group.pairs.filter((l) => l.id !== link.id)
  if (!group.entries.length) dropGroup(form, relation, group)
  if (pair) addWord(form, relation, pair)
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
  return sentenceText(best).trim().replace(/[.;]+$/, '').slice(0, 200)
}

/** Search results as options: the groups, then (`divided` from them) the words. A group's label
 * starts with the word that was found in it. */
export function wordOptions(found, form, relation, ownId, label = (l) => l.headword) {
  const joined = joinedIds(form)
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
    .filter((e) => e.id !== ownId && !isLinked(form, relation, e))
    .map((entry) => ({ value: entry.id, label: label(entry), hint: entry.gloss, serif: true, entry }))
  if (groups.length && words.length) words[0].divided = true
  return [...groups, ...words]
}
