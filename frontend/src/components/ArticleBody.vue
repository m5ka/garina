<script setup>
// The text of a wiki article (rendered by renderArticle): links within the site open in the app,
// pictures open large.
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import PictureViewer from './PictureViewer.vue'

const props = defineProps({
  article: { type: Object, required: true }, // { html, pictures } from renderArticle
  newTab: Boolean, // links open in a new tab (the editor's preview: nothing written is lost)
})
const router = useRouter()
const viewing = ref(null)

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
  if (heading && props.newTab) e.currentTarget.querySelector(`[id="${CSS.escape(url.hash.slice(1))}"]`)?.scrollIntoView({ block: 'start' })
  else if (props.newTab) window.open(url.href, '_blank', 'noopener')
  else router.push(url.pathname + url.search + url.hash)
}
</script>

<template>
  <div>
    <!-- eslint-disable-next-line vue/no-v-html -- sanitised by renderArticle -->
    <div class="article-body" @click="onClick" v-html="article.html"></div>
    <PictureViewer v-if="viewing !== null" :pictures="article.pictures" :start="viewing" @close="viewing = null" />
  </div>
</template>

<style lang="scss">
.article-body {
  container: article / inline-size;
  display: flow-root;
  font-size: 1rem;
  line-height: 1.65;
  overflow-wrap: anywhere;

  > * + *,
  blockquote > * + * { margin-top: 0.875rem; }
  h2, h3, h4, h5, h6 {
    scroll-margin-top: calc(var(--garina-header-height) + 1rem);
    font-family: var(--garina-serif);
    font-weight: 600;
    line-height: 1.3;
  }
  h2 {
    margin-top: 2rem;
    padding-bottom: 0.25rem;
    border-bottom: 1px solid var(--cds-border-subtle-01);
    font-size: 1.5rem;
    overflow: hidden; /* beside a picture, its rule stops short of it */
  }
  h3 { margin-top: 1.5rem; font-size: 1.1875rem; }
  h4, h5, h6 { margin-top: 1.25rem; font-size: 1rem; }
  > :first-child { margin-top: 0; }
  .wiki-picture + p, .wiki-picture + h2, .wiki-picture + h3 { margin-top: 0; }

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
  a { color: var(--cds-link-primary); text-decoration: none; }
  a:hover { text-decoration: underline; }
  /* a word of the dictionary */
  .entry-link {
    text-decoration: underline dotted;
    text-decoration-thickness: 1px;
    text-underline-offset: 0.2em;
  }
  .entry-link:hover { text-decoration-style: solid; }
  blockquote {
    padding: 0.125rem 0 0.125rem 1rem;
    border-left: 3px solid var(--cds-border-strong-01);
    color: var(--cds-text-secondary);
  }
  code { font-family: var(--garina-mono); font-size: 0.875em; }
  pre { padding: 0.75rem 1rem; background: var(--cds-layer-01); overflow-x: auto; }
  hr { border: 0; border-top: 1px solid var(--cds-border-subtle-01); }
  table { display: block; max-width: 100%; overflow-x: auto; border-collapse: collapse; font-size: 0.875rem; }
  th, td { padding: 0.375rem 0.75rem; border: 1px solid var(--garina-grid-line); text-align: left; vertical-align: top; overflow-wrap: normal; }
  th { background: var(--garina-gutter); font-weight: 600; }

  .wiki-picture {
    float: right;
    clear: right;
    width: min(15rem, 45cqi);
    margin: 0.375rem 0 1rem 1.5rem;
    font-size: 0.8125rem;
    line-height: 1.4;
    color: var(--cds-text-secondary);
  }
  .wiki-picture.left { float: left; clear: left; margin: 0.375rem 1.5rem 1rem 0; }
  .wiki-picture.wide { float: none; clear: both; width: auto; margin: 1.25rem 0; }
  .wiki-picture > a { display: block; background: var(--cds-layer-01); cursor: zoom-in; }
  .wiki-picture > a:focus-visible { outline: 2px solid var(--cds-focus); outline-offset: 1px; }
  .wiki-picture img { display: block; width: 100%; height: auto; max-height: 22rem; object-fit: contain; }
  .wiki-picture.wide img { max-height: 70dvh; }
  .wiki-picture figcaption { margin-top: 0.375rem; }
  .wiki-picture .translation { display: block; color: var(--cds-text-helper); font-size: 0.75rem; }
  .wiki-picture.missing { padding: 0.75rem; border: 1px dashed var(--cds-border-strong-01); color: var(--cds-text-error); }

  .infobox {
    float: right;
    clear: right;
    width: 20rem;
    margin: 0.375rem 0 1.25rem 1.75rem;
    border: 1px solid var(--cds-border-subtle-01);
    background: var(--cds-layer-01);
    font-size: 0.875rem;
    line-height: 1.45;
  }
  .infobox + p, .infobox + h2, .infobox + h3 { margin-top: 0; }
  .infobox table { display: table; width: 100%; table-layout: auto; font-size: inherit; }
  /* a faint tint of the links' blue, in either theme; the space around it is the box's own */
  .infobox caption, .infobox .infobox-heading {
    border: solid var(--cds-layer-01);
    border-width: 0.375rem 0.375rem 0.125rem;
    background: color-mix(in srgb, var(--cds-link-primary) 8%, var(--cds-layer-01));
    text-align: center;
  }
  .infobox caption {
    padding: 0.375rem 0.75rem;
    font-family: var(--garina-serif);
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
