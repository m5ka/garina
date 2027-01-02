// Interlinear glosses in the quotations of an article: a line that begins with “>:” glosses the line
// above it, word under word.
//
//   > welas esti gmān en mejami
//   >: good-NOM.SG.M be-3SG.IND.PRS man-NOM.SG in market-DAT.SG
//   > ‘The good man is in the market.’
//
// Several “>:” lines in a row stand under the same words; one without a line above it stands alone.
// A no-break space (or &nbsp;) keeps two words in one column.

const QUOTE_LINE = /^ {0,3}>/
const GLOSS_LINE = /^ {0,3}>:[ \t]*/
// what cannot be glossed: headings, lists, quotations, tables, code, infoboxes, pictures, rules
const OTHER_BLOCK = /^\s*(?:#{1,6}\s|[-*+]\s|\d+[.)]\s|>|\||```|~~~|:::|!\[|(?:[-*_][ \t]*){3,}$)/

/** Inline tokens → those of each word. Bold, links and the like over several words are repeated for each. */
function words(tokens) {
  const out = [[]]
  for (const t of tokens) {
    let pieces // of this token, by word
    if (t.type === 'br') pieces = [[], []]
    else if (t.tokens?.length) pieces = words(t.tokens).map((inner) => (inner.length ? [{ ...t, tokens: inner }] : []))
    else if (t.type === 'text') pieces = t.text.split(/[ \t\n]+/).map((text) => (text ? [{ ...t, raw: text, text }] : []))
    else pieces = [[t]]
    out.at(-1).push(...pieces[0])
    out.push(...pieces.slice(1))
  }
  return out
}
const wordsOf = (tokens) => words(tokens).filter((w) => w.length)

// Between the signs that join a gloss (- . = : / > …), what is in capitals is an abbreviation: NOM, 3SG, M.
// A word that is only “I” or “A” is a word.
const ABBREVIATION = /(?<![\p{L}\p{M}\p{N}])(?=[\p{N}]*\p{Lu})[\p{Lu}\p{N}]+(?![\p{L}\p{M}\p{N}])/gu
const markAbbreviations = (tokens) => tokens.flatMap((t) => {
  if (t.tokens?.length) return [{ ...t, tokens: markAbbreviations(t.tokens) }]
  if (t.type !== 'text') return [t]
  const out = []
  let done = 0
  for (const { 0: found, index } of t.text.matchAll(ABBREVIATION)) {
    if (index > done) out.push({ ...t, raw: t.text.slice(done, index), text: t.text.slice(done, index) })
    out.push({ type: 'glossAbbreviation', raw: found, text: found })
    done = index + found.length
  }
  if (done < t.text.length) out.push({ ...t, raw: t.text.slice(done), text: t.text.slice(done) })
  return out
})
const glossWord = (tokens) => (tokens.length === 1 && /^[IA]$/.test(tokens[0].raw) ? tokens : markAbbreviations(tokens))

/** Extensions for marked. */
export const interlinear = [
  {
    // a quotation with a gloss in it; any other is left to marked
    name: 'glossedQuote',
    level: 'block',
    tokenizer(src) {
      if (!QUOTE_LINE.test(src)) return undefined
      const all = src.split('\n')
      const end = all.findIndex((l) => !QUOTE_LINE.test(l))
      const lines = end < 0 ? all : all.slice(0, end)
      if (!lines.some((l) => GLOSS_LINE.test(l))) return undefined

      const tokens = []
      let text = [] // the lines since the last gloss
      const endText = () => {
        if (text.some((l) => l.trim())) tokens.push(...this.lexer.blockTokens(text.join('\n'), []))
        text = []
      }
      for (let i = 0; i < lines.length;) {
        if (!GLOSS_LINE.test(lines[i])) {
          text.push(lines[i++].replace(/^ {0,3}>[ \t]?/, ''))
          continue
        }
        const above = text.at(-1)?.trim() && !OTHER_BLOCK.test(text.at(-1)) ? text.pop().trim() : null
        endText()
        const glosses = []
        for (; i < lines.length && GLOSS_LINE.test(lines[i]); i++) glosses.push(lines[i].replace(GLOSS_LINE, '').trim())
        const read = (s) => wordsOf(this.lexer.inlineTokens(s))
        const rows = glosses.filter(Boolean).map((g) => read(g).map(glossWord))
        if (above || rows.length) tokens.push({ type: 'interlinear', raw: '', words: above && read(above), rows })
      }
      endText()
      return { type: 'glossedQuote', raw: lines.join('\n') + (end < 0 ? '' : '\n'), tokens }
    },
    renderer({ tokens }) { return `<blockquote>\n${this.parser.parse(tokens)}</blockquote>\n` },
  },
  {
    name: 'interlinear',
    renderer({ words: above, rows }) {
      const cell = (cls, tokens) => `<span class="${cls}">${tokens ? this.parser.parseInline(tokens) : ''}</span>`
      const columns = Math.max(above?.length || 0, ...rows.map((r) => r.length))
      // (the spaces are for copying)
      const html = Array.from({ length: columns }, (_, i) => `<span class="interlinear-word">${
        [...(above ? [cell('interlinear-text', above[i])] : []), ...rows.map((r) => cell('interlinear-gloss', r[i]))].join(' ')}</span>`)
      return `<div class="interlinear">${html.join(' ')}</div>\n`
    },
  },
  {
    name: 'glossAbbreviation',
    renderer({ text }) { return `<span class="grammar">${text}</span>` },
  },
]
