// Which pages of a book lie open together. Two at a time, the cover stands alone, as in print:
// 1 | 2 3 | 4 5 | …

/** The pages shown when `page` is open → [page] or [left, right] */
export function spreadAt(page, count, two) {
  if (!two || page === 1) return [page]
  const left = page - (page % 2)
  return left < count ? [left, left + 1] : [left]
}

/** The first page of the pages before or after those open, or null at either end. */
export function turn(page, count, two, by) {
  const open = spreadAt(page, count, two)
  const to = by > 0 ? open.at(-1) + 1 : open[0] - 1
  return to < 1 || to > count ? null : spreadAt(to, count, two)[0]
}

/** What was typed or stands in the address → a page there is. */
export function pageNumber(text, count) {
  const n = Math.trunc(Number(text))
  return n >= 1 ? Math.min(n, count) : 1
}
