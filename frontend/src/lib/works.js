// Works: translations and original writing, as text or as PDFs.
import { upload } from './api.js'

export const KINDS = [
  { value: 'translation', label: 'Translation', plural: 'Translations' },
  { value: 'original', label: 'Original work', plural: 'Original works' },
]
export const STATUSES = [
  { value: 'finished', label: 'Finished' },
  { value: 'in_progress', label: 'In progress' },
]
// suggestions for the media type, which can be anything
export const MEDIA = ['Academic article', 'Essay', 'Letter', 'Literature', 'Play', 'Poem', 'Scripture', 'Song', 'Story']

/**
 * “A Christmas Carol by Charles Dickens, translated by …” in parts: words, and { slug, title } for
 * the people (WorkByline.vue links them to their pages).
 */
export function byline(w) {
  const by = w.author ? ['by ', w.author] : []
  if (w.kind !== 'translation') return by
  const of = [w.original_title, w.original_title && by.length ? ' ' : '', ...by].filter(Boolean)
  return [...of, ...(w.translator ? [of.length ? ', translated by ' : 'translated by ', w.translator] : [])]
}

const MAX_BYTES = 25 * 1024 * 1024 // as in backend/library/files.py

export function uploadPdf(file) {
  if (file.type !== 'application/pdf' && !/\.pdf$/i.test(file.name)) throw new Error('Only PDF files can be added.')
  if (file.size > MAX_BYTES) throw new Error(`The file is too large (${fileSize(file.size)}; at most 25 MB).`)
  const data = new FormData()
  data.append('file', file, file.name)
  return upload('/work-files', data)
}

export const fileSize = (bytes) => (bytes < 1e6 ? `${Math.max(1, Math.round(bytes / 1e3))} kB` : `${(bytes / 1e6).toFixed(1)} MB`)
