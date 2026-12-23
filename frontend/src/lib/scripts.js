// Subscript and superscript in Markdown, as for chemical formulas: H~2~O, SO~4~^2−^. As in the
// editor's own Markdown (CodeMirror) there are no spaces in them, so “x^2 + y^2” and “~5 or ~6”
// stay as they are; \~ and \^ are always the signs themselves. ~~Two~~ still strike text through.
const script = (name, tag, mark) => {
  const m = `\\${mark}`
  const rule = new RegExp(`^${m}(?!${m})((?:\\\\[^\\s]|[^\\\\\\s${m}])+)${m}(?!${m})`)
  return {
    name,
    level: 'inline',
    start: (src) => { const i = src.indexOf(mark); return i < 0 ? undefined : i },
    tokenizer(src) {
      const found = rule.exec(src)
      return found ? { type: name, raw: found[0], text: found[1], tokens: this.lexer.inlineTokens(found[1]) } : undefined
    },
    renderer({ tokens }) { return `<${tag}>${this.parser.parseInline(tokens)}</${tag}>` },
  }
}

/** Extensions for marked. */
export const scripts = [script('subscript', 'sub', '~'), script('superscript', 'sup', '^')]

/** A caption without its marks, for alt texts and tooltips. */
export const withoutMarks = (s) => (s || '').replace(/([~^])((?:(?!\1)\S)+)\1/g, '$2').replace(/[*_]+/g, '')
