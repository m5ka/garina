// An article's address from its title: “Wadgarinas Urdabāgs” → wadgarinas-urdabags. Lower case,
// dashes, no length marks or other accents. Keep in step with backend/wiki/text.py (slugify),
// which has the last word: this copy previews it and names headings.
const SPECIAL = { æ: 'ae', ø: 'o', þ: 'th', ð: 'd', ß: 'ss', '·': '' }

export function slugify(title) {
  return String(title ?? '').toLowerCase()
    .replace(/[æøþðß·]/g, (c) => SPECIAL[c])
    .normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase()
    .replace(/['’‘ʼ]/g, '')
    .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '')
    .slice(0, 120).replace(/-+$/, '')
}
