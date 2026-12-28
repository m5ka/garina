// What the word list can be filtered and sorted by.
//
// FILTER GROUPS hold every filter, also those on things the grid doesn't show (etymologies,
// borrowings …); the Filters panel lists them all. SORT OPTIONS list every sort, grouped the
// same way. The grid's COLUMNS reuse both: a header menu offers its column's sort and filters.
// Filter `param`s are both URL query keys and API parameters.

/** Sort used when the URL names none (and nothing is being searched). */
export const DEFAULT_SORT = 'headword'

const periodOptions = (meta) => meta.periods.map((p) => ({ value: p.slug, label: `${p.emoji} ${p.name}` }))
const byName = (a, b) => a.name.localeCompare(b.name)

export const ORIGIN_TYPES = [
  { value: 'inherited', label: 'Inherited', help: 'from Proto-Indo-European' },
  { value: 'borrowing', label: 'Borrowed', help: 'from another language' },
  { value: 'calque', label: 'Calqued', help: 'translated part by part' },
  { value: 'derived', label: 'Formed from Oderian words', help: 'the etymology links to other entries' },
  { value: 'other', label: 'Other etymology', help: 'none of the above, e.g. imitative' },
  { value: 'none', label: 'No etymology yet' },
]

/** Filter groups, in the order the Filters panel shows them. */
export function filterGroups(meta, { affixes = false, editor = false } = {}) {
  const groups = [
    {
      key: 'word', label: affixes ? 'Affix' : 'Word', native: affixes ? 'urdēn' : 'urdā', icon: 'TextFont',
      sections: [
        { type: 'text', param: 'starts', label: 'Starts with', placeholder: 'e.g. kal' },
        {
          type: 'text', param: 'ends', label: 'Ends with', placeholder: 'e.g. tis or ā',
          help: 'Accents are ignored unless you type them: “ā” matches only long ā.',
        },
        { type: 'text', param: 'contains', label: 'Contains', placeholder: 'e.g. wad' },
        { type: 'check', param: 'homonyms', label: 'Homonyms', help: 'Spelled the same as another entry, e.g. bergas¹ and bergas².' },
      ],
    },
    {
      key: 'grammar', label: 'Grammar', native: 'gnātis', icon: 'Book',
      sections: [
        { type: 'multi', param: 'pos', label: 'Part of speech', options: meta.pos, columns: 2 },
        { type: 'check', param: 'multi_pos', label: 'Multiple parts of speech', help: 'Used as more than one, e.g. both noun and adjective.' },
        { type: 'multi', param: 'gender', label: 'Gender', options: meta.genders, columns: 2 },
        { type: 'multi', param: 'transitivity', label: 'Valency', options: meta.transitivities, columns: 2 },
        { type: 'multi', param: 'stem', label: 'Stem', options: meta.stems, columns: 2 },
      ],
    },
    {
      key: 'meaning', label: 'Meaning', native: 'meinam', icon: 'Chat',
      sections: [
        { type: 'text', param: 'meaning', label: 'Meaning contains', placeholder: 'e.g. river' },
        {
          type: 'multi', param: 'tag', label: 'Topics', searchable: true,
          options: [...meta.tags].sort(byName)
            .map((t) => ({ value: String(t.id), label: `${t.emoji} ${t.name}`.trim(), count: t.gloss_count })),
        },
        {
          type: 'multi', param: 'label', label: 'Usage labels', searchable: true,
          options: [...meta.labels].sort(byName).map((l) => ({ value: l.name, label: l.name })),
        },
        { type: 'check', param: 'examples', label: 'Has example sentences' },
        { type: 'check', param: 'citations', label: 'Has citations', help: 'Passages quoted from a source.' },
        { type: 'check', param: 'synonyms', label: 'Has synonyms' },
      ],
    },
    {
      key: 'history', label: 'History', native: 'wittarī', icon: 'Time',
      sections: [
        { type: 'multi', param: 'origin', label: 'First attested', options: periodOptions(meta), columns: 2 },
        { type: 'select', param: 'period', label: 'In use during', empty: 'Any period', options: periodOptions(meta) },
        { type: 'check', param: 'later', label: 'Gained meanings in a later period' },
        { type: 'check', param: 'obsolete', label: 'No longer in use' },
        { type: 'daterange', param: 'date_from', to: 'date_to', label: 'Coined between' },
      ],
    },
    {
      key: 'etymology', label: 'Etymology', native: 'urāds', icon: 'Tree',
      sections: [
        { type: 'multi', param: 'etym_type', label: 'Kind of origin', options: ORIGIN_TYPES },
        {
          type: 'multi', param: 'language', label: 'Inherited, borrowed or calqued from', searchable: true,
          help: 'With “Borrowed” or “Calqued” ticked above, only that kind.',
          options: meta.languages.filter((l) => !l.ignored && l.entry_count).sort(byName)
            .map((l) => ({ value: String(l.id), label: l.name, count: l.entry_count })),
        },
        {
          type: 'multi', param: 'root', label: 'From the root', searchable: true,
          help: 'Inherited words filed under a root, e.g. *h₂wes-.',
          options: (meta.roots || []).filter((r) => r.count)
            .map((r) => ({ value: String(r.id), label: r.meaning ? `${r.form} ‘${r.meaning}’` : r.form, count: r.count })),
        },
        {
          type: 'multi', param: 'cognate', label: 'Has cognates in', searchable: true,
          options: meta.languages.filter((l) => l.cognate_count).sort(byName)
            .map((l) => ({ value: String(l.id), label: l.name, count: l.cognate_count })),
        },
        {
          type: 'entry', param: 'formed_with', label: 'Formed with',
          placeholder: 'an affix or word, e.g. -tis',
          help: 'Words whose etymology links to this entry.',
        },
        { type: 'text', param: 'etymology', label: 'Etymology text contains', placeholder: 'e.g. PIE, *bʰer-, ćhaj' },
      ],
    },
  ]
  if (meta.varieties.length) {
    groups.splice(1, 0, {
      key: 'variety', label: 'Variety', icon: 'Language',
      sections: [
        {
          type: 'select', param: 'variety', label: 'Show words in', empty: 'Any variety',
          options: meta.varieties.map((v) => ({ value: v.slug, label: v.name })),
        },
        {
          type: 'check', param: 'variety_only', needs: 'variety', label: 'Only words of this variety',
          help: 'Those that belong to it, or have a form or a meaning in it. Otherwise standard words are shown too.',
        },
      ],
    })
  }
  if (editor) {
    groups.push({
      key: 'editorial', label: 'Editorial', native: 'frmeditis', icon: 'WarningAlt',
      sections: [
        { type: 'check', param: 'review', label: 'Needs review' },
        { type: 'check', param: 'no_root', label: 'Inherited, no root yet' },
      ],
    })
  }
  return groups
}

/** Every sort, grouped like the filters. `asc` is the natural order (shown with ↓). */
export function sortOptions({ affixes = false, editor = false } = {}) {
  const list = [
    { field: 'headword', group: 'Word', label: affixes ? 'Affix' : 'Word', asc: 'A → Z', desc: 'Z → A' },
    { field: 'length', group: 'Word', label: 'Length', asc: 'Shortest first', desc: 'Longest first' },
    { field: 'id', group: 'Word', label: 'Entry number', asc: 'Lowest first', desc: 'Highest first' },
    { field: 'pos', group: 'Grammar', label: 'Part of speech', asc: 'A → Z', desc: 'Z → A' },
    { field: 'gender', group: 'Grammar', label: 'Gender / valency', asc: 'A → Z', desc: 'Z → A' },
    { field: 'stem', group: 'Grammar', label: 'Stem', asc: 'A → Z', desc: 'Z → A' },
    { field: 'meaning', group: 'Meaning', label: 'Meaning', asc: 'A → Z', desc: 'Z → A' },
    { field: 'meanings', group: 'Meaning', label: 'Number of meanings', asc: 'Most first', desc: 'Fewest first' },
    { field: 'tags', group: 'Meaning', label: 'Number of topics', asc: 'Most first', desc: 'Fewest first' },
    { field: 'period', group: 'History', label: 'Period first attested', asc: 'Oldest first', desc: 'Newest first' },
    { field: 'date', group: 'History', label: 'Date coined', asc: 'Oldest first', desc: 'Newest first' },
    {
      field: 'origin_type', group: 'Etymology', label: 'Kind of origin',
      asc: 'Inherited, borrowed, calqued, formed, other', desc: 'Other, formed, calqued, borrowed, inherited',
    },
    { field: 'language', group: 'Etymology', label: 'Source language', asc: 'A → Z', desc: 'Z → A' },
    { field: 'derived', group: 'Etymology', label: 'Words formed from it', asc: 'Most first', desc: 'Fewest first' },
    { field: 'cognates', group: 'Etymology', label: 'Number of cognates', asc: 'Most first', desc: 'Fewest first' },
    { field: 'etymology', group: 'Etymology', label: 'Etymology text', asc: 'A → Z', desc: 'Z → A' },
  ]
  if (editor) list.push({ field: 'updated', group: 'Editorial', label: 'Last edited', asc: 'Most recent first', desc: 'Least recent first' })
  return list
}

/** Grid columns: header labels plus the sort and filters their header menu offers. */
export function columns(meta, opts = {}) {
  const { affixes = false } = opts
  const sections = Object.fromEntries(filterGroups(meta, opts).flatMap((g) => g.sections).map((s) => [s.param, s]))
  const sorts = Object.fromEntries(sortOptions(opts).map((s) => [s.field, s]))
  // a column can offer several sorts (the grammar column: part of speech, gender, stem)
  const col = (key, label, en, cls, sortFields, params = [], extra = {}) => ({
    key, label, en, cls, ...extra,
    sorts: [sortFields].flat().filter(Boolean).map((f) => sorts[f]),
    sections: params.map((p) => (params.length === 1 && ['pos', 'stem'].includes(p) ? { ...sections[p], label: 'Show only' } : sections[p])),
  })
  return [
    col('id', '#', 'number', 'gutter', 'id'),
    // the word with its Etruscan spelling under it
    col('word', 'urdā', affixes ? 'affix' : 'word', 'c-word', 'headword', ['starts', 'ends', 'contains', 'homonyms']),
    // part of speech, gender or valency, and stem in one column: “n. m · a-stem”
    col('grammar', 'gnātis', affixes ? 'forms' : 'grammar', 'c-grammar', ['pos', 'gender', 'stem'],
      ['pos', 'multi_pos', 'gender', 'transitivity', 'stem']),
    col('meaning', 'meinam', affixes ? 'usage' : 'meaning', 'c-meaning', 'meaning', ['meaning', 'label', 'examples', 'citations', 'synonyms']),
    col('period', 'laiqam', 'period', 'c-period', 'period', ['origin', 'period', 'later', 'obsolete']),
    col('tags', 'genai', 'topics', 'c-tags', 'tags', ['tag']),
    col('date', 'deinas', 'coined', 'c-date', 'date', ['date_from']),
  ]
}

/** Every filter parameter, in the order chips are shown. */
export const FILTER_PARAMS = [
  'variety', 'variety_only', 'starts', 'ends', 'contains', 'homonyms', 'pos', 'multi_pos', 'gender', 'transitivity', 'stem', 'meaning', 'tag', 'label',
  'examples', 'citations', 'synonyms', 'origin', 'period', 'later', 'obsolete', 'date_from', 'date_to', 'etym_type', 'language', 'cognate',
  'root', 'borrow_kind', 'borrowed', 'formed_with', 'etymology', 'review', 'no_root',
]
export const BOOLEAN_PARAMS = new Set(['examples', 'citations', 'synonyms', 'homonyms', 'multi_pos', 'later', 'obsolete', 'review', 'borrowed', 'no_root', 'variety_only'])

/** Query parameters a section writes (a date range writes two). */
export const sectionParams = (s) => (s.to ? [s.param, s.to] : [s.param])

export const splitList = (v) => (v ? String(v).split(',').filter(Boolean) : [])

/** Human-readable description of one active filter, for the chips above the grid. */
export function describeFilter(param, value, groups, names = {}) {
  const sections = groups.flatMap((g) => g.sections.map((s) => ({ ...s, group: g.key })))
  const section = sections.find((s) => s.param === param || s.to === param)
  const labelFor = (v) => section?.options?.find((o) => o.value === v)?.label ?? v
  const list = () => splitList(value).map(labelFor).join(' or ')
  const text = {
    variety: () => `in ${labelFor(value)}`,
    variety_only: () => 'only this variety',
    starts: () => `starts with “${value}”`,
    ends: () => `ends with “${value}”`,
    contains: () => `contains “${value}”`,
    pos: list,
    multi_pos: () => 'multiple parts of speech',
    gender: list,
    transitivity: list,
    stem: () => `${list()} stem`,
    meaning: () => `meaning contains “${value}”`,
    label: () => `labelled ${list()}`,
    examples: () => 'has examples',
    citations: () => 'has citations',
    synonyms: () => 'has synonyms',
    homonyms: () => 'homonyms',
    origin: () => `first attested: ${list()}`,
    period: () => `in use during ${labelFor(value)}`,
    later: () => 'gained later meanings',
    obsolete: () => 'no longer in use',
    tag: () => `topic: ${list()}`,
    date_from: () => `coined from ${value}`,
    date_to: () => `coined until ${value}`,
    review: () => 'needs review',
    formed_with: () => `formed with ${names[value] || `#${value}`}`,
    language: () => `from ${list()}`,
    cognate: () => `cognates in ${list()}`,
    root: () => `from ${list()}`,
    no_root: () => 'inherited, no root yet',
    etym_type: () => list().toLowerCase(),
    etymology: () => `etymology contains “${value}”`,
    borrow_kind: () => (value === 'calque' ? 'calques only' : 'borrowings only'),
    borrowed: () => 'borrowed or calqued',
  }[param]
  return { text: text ? text() : `${param}: ${value}`, group: section?.group || 'etymology' }
}
