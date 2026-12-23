<script setup>
// The editor's popup for a picture in an article: its caption and where it stands.
import { nextTick, onMounted, ref } from 'vue'
import { POSITIONS, plainLinkText } from '../lib/mdlink.js'

const props = defineProps({
  picture: { type: Object, default: null }, // the library picture (null: not there any more)
  caption: { type: String, default: '' },
  position: { type: String, default: '' },
})
const emit = defineEmits(['update', 'remove', 'close'])
const caption = ref(plainLinkText(props.caption))
const position = ref(POSITIONS.some((p) => p.value === props.position) ? props.position : '')
const box = ref(null)
onMounted(async () => {
  await nextTick()
  box.value?.querySelector('textarea')?.focus()
})
const update = () => emit('update', { caption: caption.value, position: position.value })
</script>

<template>
  <form ref="box" class="md-popup" role="dialog" aria-label="Picture" @submit.prevent="update" @keydown.esc.stop.prevent="emit('close')">
    <div v-if="picture" class="picture-row">
      <img :src="picture.thumb" alt="" />
      <div>
        <strong>{{ picture.title || 'Untitled' }}</strong>
        <RouterLink :to="{ name: 'pictures', query: { edit: picture.id } }" target="_blank" class="open">Its details and credit</RouterLink>
      </div>
    </div>
    <p v-else class="problem">This picture is not in the library.</p>
    <div>
      <label class="cds--label" for="pp-caption">Caption (**bold**, *italics*)</label>
      <textarea id="pp-caption" v-model="caption" class="cds--text-area" rows="2" maxlength="500" :placeholder="picture?.description || 'none'" @keydown.enter.exact.prevent="update"></textarea>
      <p v-if="picture?.description" class="popup-hint">Left empty, the library’s caption is shown.</p>
    </div>
    <AppDropdown v-model="position" label="Position" :options="POSITIONS" />
    <div class="popup-buttons">
      <button type="submit" class="cds--btn cds--btn--primary cds--btn--sm">Update</button>
      <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm" @click="emit('remove')">Remove picture</button>
      <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm" @click="emit('close')">Cancel</button>
    </div>
  </form>
</template>
