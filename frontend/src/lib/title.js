// The browser tab title: “part · part · Oderian dictionary”, or just the site name.
export const SITE_TITLE = 'Oderian dictionary'

export function setTitle(...parts) {
  document.title = [...parts.filter(Boolean), SITE_TITLE].join(' · ')
}
