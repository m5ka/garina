<script setup>
// One of a verb's tables (see verbGroups in lib/inflection.js). What is in a cell can be put in the
// slot: the editor has fields there.
import { cellText } from '../lib/inflection.js'

defineProps({ group: { type: Object, required: true }, spell: { type: Function, default: (text) => text } })
</script>

<template>
  <table>
    <thead>
      <tr>
        <td></td>
        <th v-for="c in group.columns" :key="c" scope="col">{{ c }}</th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="r in group.rows" :key="r.label">
        <th scope="row"><abbr :title="r.title">{{ r.label }}</abbr></th>
        <template v-for="(c, i) in r.cells" :key="i">
          <td v-if="c" :rowspan="c.span" class="word-type"><slot :cell="c">{{ spell(cellText(c.forms)) }}</slot></td>
        </template>
      </tr>
    </tbody>
  </table>
</template>

<style scoped>
table {
  width: 100%;
  max-width: 28rem;
  border-collapse: collapse;
  table-layout: fixed;
}
th,
td {
  padding: 0.25rem 0.5rem;
  text-align: left;
  border-top: 1px solid var(--color-line);
  overflow-wrap: anywhere;
}
thead th,
thead td {
  border-top: 0;
}
th {
  font-weight: 400;
  font-size: 0.875rem;
  color: var(--color-ink-soft);
}
thead td,
tbody th {
  width: 4.5rem;
}
tbody th {
  font-style: italic;
  abbr { text-decoration: none; }
}
td {
  font-size: 1.0625rem;
}
</style>
