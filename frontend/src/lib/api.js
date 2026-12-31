import { reach } from './connection.js'

export class ApiError extends Error {
  constructor(status, message, code = '') {
    super(message)
    this.status = status
    this.code = code
  }
}

/** Whether the site is in trouble (no connection, an error of the server), rather than the request at fault. */
export const isTrouble = (e) => !(e instanceof ApiError) || e.status >= 500

function csrfToken() {
  return document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ?? ''
}

function messageFrom(data, status) {
  const detail = data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length) {
    // django-ninja validation error: [{loc: [...], msg: "..."}]
    return detail.map((d) => `${(d.loc || []).slice(1).join(' › ')}: ${d.msg}`).join('\n')
  }
  if (status === 401) return 'Please sign in again.'
  if (status === 403) return 'You are not allowed to do that.'
  return `Something went wrong (error ${status}).`
}

export async function request(method, url, body, { signal } = {}) {
  const res = await reach(`/api${url}`, {
    method,
    signal,
    credentials: 'same-origin',
    headers: {
      Accept: 'application/json',
      ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      ...(method !== 'GET' ? { 'X-CSRFToken': csrfToken() } : {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  if (res.status === 204) return null
  const data = await res.json().catch(() => null)
  if (!res.ok) throw new ApiError(res.status, messageFrom(data, res.status), data?.code || '')
  return data
}

// a file upload (multipart): the browser sets the content type with its boundary
export async function upload(url, formData) {
  const res = await reach(`/api${url}`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { Accept: 'application/json', 'X-CSRFToken': csrfToken() },
    body: formData,
  })
  const data = await res.json().catch(() => null)
  if (res.status === 413) throw new ApiError(413, 'The file is too large.')
  if (!res.ok) throw new ApiError(res.status, messageFrom(data, res.status), data?.code || '')
  return data
}

export const api = {
  get: (url, params) => {
    const qs = params
      ? '?' + new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v != null && v !== false))
      : ''
    return request('GET', url + qs)
  },
  post: (url, body = {}, options) => request('POST', url, body, options),
  put: (url, body) => request('PUT', url, body),
  delete: (url) => request('DELETE', url),
}
