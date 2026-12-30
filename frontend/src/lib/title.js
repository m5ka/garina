// The browser tab title: “part · part · Oderian”, or just the site name.
export const SITE_TITLE = 'Oderian'

export function setTitle(...parts) {
  document.title = [...parts.filter(Boolean), SITE_TITLE].join(' · ')
}
