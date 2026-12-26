<script setup>
// “+ Variety”: pick a variety (dialect) of Oderian, or add a new one by typing its name.
import { computed } from 'vue'
import { api } from '../lib/api.js'
import { loadMeta, store, toast } from '../lib/store.js'
import AddPicker from './AddPicker.vue'

const props = defineProps({
  label: { type: String, required: true },
  name: { type: String, required: true }, // as AddPicker's
  taken: { type: Array, default: () => [] }, // ids of those already picked
})
const emit = defineEmits(['pick'])

const options = computed(() => store.meta.varieties.filter((v) => !props.taken.includes(v.id))
  .map((v) => ({ value: v.id, label: v.name, variety: v })))
async function pick(option) {
  let { variety } = option
  if (option.create) {
    try {
      variety = await api.post('/varieties', { name: option.create })
      await loadMeta()
    } catch (e) {
      toast('Could not add the variety', { kind: 'error', subtitle: e.message })
      return
    }
  }
  if (!props.taken.includes(variety.id)) emit('pick', { id: variety.id, slug: variety.slug, name: variety.name })
}
</script>

<template>
  <AddPicker :label="label" :name="name" placeholder="name of the variety" :options="options" :create-label="(t) => `Add “${t}” as a new variety`" @pick="pick" />
</template>
