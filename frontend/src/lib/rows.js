// What a row of the word list says, however the list is shown.
import { affixType, genderAbbr, posAbbr, transAbbr } from './format.js'
import { oderian } from './settings.js'

/** The word as the list shows it: its first form in the chosen variety, if it has one. */
export const shownWord = (r) => r.variety_forms[0] || r.headword
export const moreForms = (r) => oderian((r.variety_forms.length ? r.variety_forms.slice(1) : r.forms).join(', '))
export const standardWord = (r) => (r.variety_forms.length ? `Standard Oderian: ${oderian(r.headword)}` : null)

const grammar = (p) => [genderAbbr(p.gender), transAbbr(p.transitivity)].filter(Boolean).join(' ')
const stemLabel = (s) => (s === 'cons stem' ? 'cons. stem' : s || '')
/** One line per part of speech, as a dictionary has it: “n. m · a-stem”, “v. tr.”, “adj.” */
export function grammarLines(r) {
  const lines = r.parts_of_speech.map((p) => ({
    pos: r.kind === 'affix' ? (p.pos ? posAbbr(p.pos) : '') : posAbbr(p.pos),
    rest: [grammar(p), stemLabel(p.stem)].filter(Boolean).join(' · '),
  })).filter((l) => l.pos || l.rest)
  if (!lines.length && r.kind === 'affix') lines.push({ pos: affixType(r.headword), rest: '' })
  return [...new Set(lines.map((l) => [l.pos, l.rest].filter(Boolean).join(' ')))]
}

/** Which form of a word was searched for (“genitive plural”); of many, the first two. */
export const formLabels = ({ labels }) => labels.slice(0, 2).join('; ') + (labels.length > 2 ? ` and ${labels.length - 2} more` : '')
