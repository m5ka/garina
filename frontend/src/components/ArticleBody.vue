<script setup>
// The text of an encyclopedia article, page or work (rendered by renderArticle): links within the site open in the app,
// pictures open large.
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import PictureViewer from './PictureViewer.vue'
import WordLookup from './WordLookup.vue'

const props = defineProps({
  article: { type: Object, required: true }, // { html, pictures } from renderArticle
  newTab: Boolean, // links open in a new tab (the editor's preview: nothing written is lost)
  lookup: Boolean, // the text is Oderian: a word selected in it can be looked up
})
const router = useRouter()
const viewing = ref(null)
const body = ref(null)

function onClick(e) {
  const a = e.target.closest('a[href]')
  if (!a || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return
  if (a.dataset.index) {
    e.preventDefault()
    viewing.value = Number(a.dataset.index)
    return
  }
  const url = new URL(a.href, location.href)
  if (url.origin !== location.origin) return // opens in a new tab by itself
  const heading = a.getAttribute('href').startsWith('#')
  e.preventDefault()
  if (heading && props.newTab) showHeading(e.currentTarget.querySelector(`[id="${CSS.escape(url.hash.slice(1))}"]`))
  else if (props.newTab) window.open(url.href, '_blank', 'noopener')
  else router.push(url.pathname + url.search + url.hash)
}
/** In the editor, the preview may scroll by itself: then the page stays where it is. */
function showHeading(el) {
  const pane = el?.closest('.pane-preview')
  if (pane && pane.scrollHeight > pane.clientHeight) pane.scrollTop += el.getBoundingClientRect().top - pane.getBoundingClientRect().top - 16
  else el?.scrollIntoView({ block: 'start' })
}
</script>

<template>
  <div>
    <!-- eslint-disable-next-line vue/no-v-html -- sanitised by renderArticle -->
    <div ref="body" class="article-body" @click="onClick" v-html="article.html"></div>
    <WordLookup v-if="lookup" :text="body" />
    <PictureViewer v-if="viewing !== null" :pictures="article.pictures" :start="viewing" :thumb="(i) => body.querySelector(`a[data-index='${i}']`)" @close="viewing = null" />
  </div>
</template>

<style>
.article-body {
  container: article / inline-size;
  display: flow-root;
  font-size: 1rem;
  line-height: 1.65;
  overflow-wrap: anywhere;

  > * + *,
  blockquote > * + * { margin-top: 0.875rem; }
  h2, h3, h4, h5, h6 {
    scroll-margin-top: calc(var(--spacing-header) + 1rem + var(--contents-bar, 0rem));
    font-weight: 600;
    line-height: 1.3;
  }
  h2 {
    margin-top: 2rem;
    font-size: 1.5rem;
    overflow: hidden; /* beside a picture, its rule stops short of it */
  }
  h3 { margin-top: 1.5rem; font-size: 1.1875rem; }
  h4, h5, h6 { margin-top: 1.25rem; font-size: 1rem; }
  /* the first text, also after pictures or an infobox */
  > :not(.wiki-picture, .infobox, :not(.wiki-picture, .infobox) ~ *),
  blockquote > :not(.wiki-picture, .infobox, :not(.wiki-picture, .infobox) ~ *) { margin-top: 0; }
  /* further down, a picture starts level with the text beside it, not in the gap above */
  > :not(.wiki-picture, .infobox):has(+ :is(.wiki-picture, .infobox)),
  blockquote > :not(.wiki-picture, .infobox):has(+ :is(.wiki-picture, .infobox)) { margin-bottom: 0.875rem; }

  ul, ol { padding-left: 1.5rem; }
  ul { list-style: disc; }
  ol { list-style: decimal; }
  /* beside a picture on the left, bullets keep to their list */
  ul, ol { overflow: hidden; }
  li + li, li > ul, li > ol { margin-top: 0.25rem; }
  strong { font-weight: 600; }
  em { font-style: italic; }
  sup { vertical-align: super; font-size: 0.75em; line-height: 0; }
  sub { vertical-align: sub; font-size: 0.75em; line-height: 0; }
  a { color: var(--color-link); text-decoration: none; }
  a:hover { text-decoration: underline; }
  /* a word of the dictionary */
  .entry-link {
    text-decoration: underline dotted;
    text-decoration-thickness: 1px;
    text-underline-offset: 0.2em;
  }
  .entry-link:hover { text-decoration-style: solid; }
  blockquote {
    padding: 0.25rem 0 0.25rem 1.25rem;
    border-left: 0.1875rem solid var(--color-fill-strong);
  }
  /* words with their glosses under them: see lib/interlinear.js */
  .interlinear { display: flex; flex-wrap: wrap; gap: 0.5rem 1rem; }
  .interlinear-word { display: flex; flex-direction: column; max-width: 100%; }
  .interlinear-text, .interlinear-gloss { min-height: 1lh; } /* also where a word is missing */
  .interlinear-gloss { font-size: 0.875rem; line-height: 1.4; color: var(--color-ink-soft); }
  .interlinear .grammar {
    font-variant-caps: all-small-caps; /* unlike text-transform, copies as typed: ACC */
    letter-spacing: 0.03em;
  }
  /* a translation keeps close to what it translates */
  blockquote > .interlinear + p { margin-top: 0.375rem; }
  code { font-family: var(--font-data); font-size: 0.875em; }
  pre { padding: 0.75rem 1rem; border-radius: 1rem; background: var(--color-surface); overflow-x: auto; }
  hr { border: 0; border-top: 1px solid var(--color-line); }
  table { display: block; max-width: 100%; overflow-x: auto; border-collapse: collapse; font-size: 0.875rem; }
  th, td { padding: 0.375rem 0.75rem; border-block: 1px solid var(--color-line); text-align: left; vertical-align: top; overflow-wrap: normal; }
  th { color: var(--color-ink-soft); font-weight: 600; }
  /* merged cells, and headings over several columns or across the table: see lib/table.js */
  [rowspan] { vertical-align: middle; }
  [scope='colgroup'] { text-align: center; }
  tbody [scope='colgroup'] { background: var(--color-surface); text-align: left; }
  [align='left'] { text-align: left; }
  [align='center'] { text-align: center; }
  [align='right'] { text-align: right; }

  .wiki-picture {
    float: right;
    clear: right;
    width: min(15rem, 45cqi);
    margin: 0.375rem 0 1rem 1.5rem;
    font-size: 0.8125rem;
    line-height: 1.4;
    color: var(--color-ink-soft);
  }
  .wiki-picture.left { float: left; clear: left; margin: 0.375rem 1.5rem 1rem 0; }
  .wiki-picture.wide { float: none; clear: both; width: auto; margin: 1.25rem 0; }
  .wiki-picture > a { display: block; overflow: hidden; border-radius: 1rem; background: var(--color-surface); cursor: zoom-in; }
  .wiki-picture > a:focus-visible { outline: 2px solid var(--color-focus); outline-offset: 1px; }
  .wiki-picture img { display: block; width: 100%; height: auto; max-height: 22rem; object-fit: contain; }
  .wiki-picture.wide img { max-height: 70dvh; }
  .wiki-picture figcaption { margin-top: 0.375rem; }
  .wiki-picture .translation { display: block; color: var(--color-ink-faint); font-size: 0.75rem; }
  .wiki-picture.missing { padding: 0.75rem; border-radius: 1rem; border: 1px dashed var(--color-line-strong); color: var(--color-danger); }

  .infobox {
    float: right;
    clear: right;
    width: 20rem;
    margin: 0.375rem 0 1.25rem 1.75rem;
    overflow: hidden;
    border-radius: var(--radius-panel);
    background: var(--color-surface);
    font-size: 0.875rem;
    line-height: 1.45;
  }
  .infobox table { display: table; width: 100%; table-layout: auto; font-size: inherit; }
  .infobox caption, .infobox .infobox-heading {
    background: var(--color-fill);
    text-align: center;
  }
  .infobox caption {
    padding: 0.375rem 0.75rem;
    font-size: 1.125rem;
    font-weight: 600;
    line-height: 1.3;
  }
  .infobox th, .infobox td { padding: 0.3125rem 0.75rem; border: 0; background: none; overflow-wrap: anywhere; }
  .infobox th[scope="row"] { width: 36%; padding-right: 0.25rem; overflow-wrap: break-word; }
  .infobox tr:first-child > :not(.infobox-heading) { padding-top: 0.5rem; }
  .infobox tr:last-child > * { padding-bottom: 0.625rem; }
  .infobox .infobox-heading { padding: 0.25rem 0.75rem; }
  .infobox td[colspan] { text-align: center; }
  .infobox-pictures { display: flex; gap: 0.5rem; align-items: flex-start; }
  .infobox .wiki-picture { float: none; flex: 1 1 0; min-width: 0; width: auto; margin: 0; font-size: 0.75rem; }
  .infobox .wiki-picture figcaption { margin-top: 0.25rem; }
  .infobox-icon { display: inline-block; vertical-align: middle; cursor: zoom-in; }
  .infobox-icon img { display: block; width: auto; height: auto; max-width: 100%; max-height: 3rem; }
}
@container article (max-width: 40rem) {
  .article-body .infobox { float: none; width: auto; max-width: 26rem; margin: 1.25rem auto; }
}
@container article (max-width: 28rem) {
  .article-body .wiki-picture,
  .article-body .wiki-picture.left {
    float: none;
    width: auto;
    margin: 1.25rem 0;
  }
}
</style>
