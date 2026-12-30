// The picture library: uploads (prepared in the browser first), imports from Wikimedia
// Commons, licences. A large photo is scaled
// down here (the server keeps at most 1600 px anyway), so the upload is small and quick; the
// server checks and re-encodes whatever it gets.
import { api, upload } from './api.js'

export const ACCEPT = 'image/jpeg,image/png,image/webp,image/gif'
const TYPES = new Set(ACCEPT.split(','))
const MAX_SIDE = 2400
const SEND_AS_IS = 3 * 1024 * 1024

async function scaled(file) {
  let bitmap
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' })
  } catch {
    return file // the server decides
  }
  const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height))
  if (scale === 1 && file.size <= SEND_AS_IS) {
    bitmap.close()
    return file
  }
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(bitmap.width * scale)
  canvas.height = Math.round(bitmap.height * scale)
  canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height)
  bitmap.close()
  // a photo as JPEG; a PNG, WebP or GIF (perhaps transparent) as WebP where the browser can
  const blob = (type, quality) => new Promise((resolve) => canvas.toBlob(resolve, type, quality))
  let out = file.type === 'image/jpeg' ? await blob('image/jpeg', 0.9) : await blob('image/webp', 0.9)
  if (!out || (out.type !== 'image/webp' && out.type !== 'image/jpeg')) out = await blob('image/jpeg', 0.9)
  return out && out.size < file.size ? out : file
}

async function send(url, file) {
  if (!TYPES.has(file.type)) throw new Error(`${file.name || 'That file'}: only JPEG, PNG, WebP and GIF pictures can be added.`)
  const data = new FormData()
  data.append('file', await scaled(file), file.name || 'picture')
  return upload(url, data)
}
export const uploadPicture = (file) => send('/pictures', file)
// another file in a picture's place, wherever it is used
export const replacePicture = (id, file) => send(`/pictures/${id}/file`, file)

// files from a drop or a paste
export function imageFiles(dataTransfer) {
  return [...(dataTransfer?.files || [])].filter((f) => f.type.startsWith('image/'))
}

// a file on Wikimedia Commons, with its author, licence and source → { picture, new, warnings }
export function importFromCommons(url) {
  return api.post('/pictures/commons', { url })
}

// common licences, for the library's licence field (the link is filled in when empty)
export const LICENCES = [
  { name: 'Public domain', url: '' },
  { name: 'CC0 1.0', url: 'https://creativecommons.org/publicdomain/zero/1.0/' },
  { name: 'CC BY 4.0', url: 'https://creativecommons.org/licenses/by/4.0/' },
  { name: 'CC BY 3.0', url: 'https://creativecommons.org/licenses/by/3.0/' },
  { name: 'CC BY 2.0', url: 'https://creativecommons.org/licenses/by/2.0/' },
  { name: 'CC BY-SA 4.0', url: 'https://creativecommons.org/licenses/by-sa/4.0/' },
  { name: 'CC BY-SA 3.0', url: 'https://creativecommons.org/licenses/by-sa/3.0/' },
  { name: 'CC BY-SA 2.5', url: 'https://creativecommons.org/licenses/by-sa/2.5/' },
  { name: 'CC BY-SA 2.0', url: 'https://creativecommons.org/licenses/by-sa/2.0/' },
  { name: 'GFDL', url: 'https://www.gnu.org/licenses/fdl-1.3.html' },
  { name: 'Own work', url: '' },
  { name: 'Used with permission', url: '' },
]

// where a picture comes from, for its credit: “Wikimedia Commons”, or the site's name
export function sourceName(url) {
  try {
    const host = new URL(url).hostname.replace(/^www\./, '')
    return host === 'commons.wikimedia.org' ? 'Wikimedia Commons' : host
  } catch {
    return ''
  }
}

// what a meaning shows under a picture: its own caption and translation, else the picture's
export function captionOf(p) {
  if (p.caption) return { caption: p.caption, translation: p.caption_translation || '' }
  return { caption: p.default_caption ?? p.description ?? '', translation: p.default_translation ?? p.translation ?? '' }
}
