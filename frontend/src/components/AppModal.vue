<script setup>
// A dialog over the page, on the browser's own <dialog>: it keeps the focus inside, closes on Esc and
// lies above everything else. `sticky`: a click outside does not close it.
//   <AppModal :open="open" title="Settings" @close="open = false">
//     … <template #footer="{ close }"><button class="btn btn-secondary" @click="close">Done</button></template>
//   </AppModal>
// It is in the page only while open. Password managers count every <dialog> and popover, closed ones
// too, as something that may cover their menu: Bitwarden turns its menu off when there are many.
import { nextTick, onMounted, provide, ref, useId, watch } from 'vue'
import AppIcon from './AppIcon.vue'

const props = defineProps({
  open: Boolean,
  title: { type: String, required: true },
  label: { type: String, default: '' }, // small, above the title
  size: { type: String, default: 'xs' }, // xs | sm | lg
  sticky: Boolean,
  keep: Boolean, // stays in the page when closed
})
const emit = defineEmits(['close'])

const dialog = ref(null)
const titleId = useId()
provide('floating-place', dialog) // lists that open in it have to be inside it

const present = ref(props.open || props.keep)
watch(() => props.open, (open) => { if (open) present.value = true })
function sync() {
  if (props.open && !dialog.value.open) dialog.value.showModal()
  else if (!props.open) dialog.value?.close()
}
onMounted(sync)
watch(() => props.open, sync, { flush: 'post' })
const close = () => dialog.value.close()
// the browser tells of a closing a little later: by then it may have been opened again
async function onClosed() {
  if (props.open && !dialog.value?.open) emit('close')
  if (props.keep) return
  await nextTick()
  await Promise.allSettled((dialog.value?.getAnimations() ?? []).map((a) => a.finished)) // it fades out
  if (!props.open && !dialog.value?.open) present.value = false
}
</script>

<template>
  <!-- keys pressed in it are not for the page below (the word list listens on the window) -->
  <dialog
    v-if="present"
    ref="dialog"
    class="modal"
    :class="`modal-${size}`"
    :aria-labelledby="titleId"
    @close="onClosed"
    @keydown.stop
    @pointerdown.self="sticky || close()"
  >
    <div class="modal-box">
      <header>
        <p v-if="label" class="label">{{ label }}</p>
        <h2 :id="titleId" class="title-2">{{ title }}</h2>
      </header>
      <div class="modal-body"><slot :close="close"></slot></div>
      <footer v-if="$slots.footer"><slot name="footer" :close="close"></slot></footer>
      <!-- last, so that the dialog opens with the focus on its first field or button -->
      <button type="button" class="btn btn-icon modal-close" aria-label="Close" @click="close"><AppIcon name="Close" :size="20" /></button>
    </div>
  </dialog>
</template>

<style scoped>
.modal {
  margin: auto;
  width: min(100vw - 2rem, 28rem);
  max-height: calc(100dvh - 4rem);
  overflow: auto;
  border-radius: var(--radius-panel);
  background: var(--color-raised);
  color: var(--color-ink);
  box-shadow: var(--shadow-float);
  overscroll-behavior: contain;
  opacity: 0;
  translate: 0 0.5rem;
  transition: opacity 0.16s, translate 0.16s var(--ease-out), display 0.16s allow-discrete, overlay 0.16s allow-discrete;

  &[open] {
    opacity: 1;
    translate: none; /* not 0: a list floating in it would then be placed from the dialog, not the window */
    @starting-style {
      opacity: 0;
      translate: 0 0.5rem;
    }
  }
  &::backdrop {
    background: var(--color-scrim);
  }
}
.modal-sm {
  width: min(100vw - 2rem, 34rem);
}
.modal-lg {
  width: min(100vw - 2rem, 52rem);
}
.modal-box {
  display: grid;
  gap: 1.25rem;
  padding: 1.5rem;
}
header {
  padding-right: 2.5rem;
}
.modal-close {
  position: absolute;
  top: 0.75rem;
  right: 0.75rem;
}
footer {
  display: flex;
  justify-content: flex-end;
  gap: 0.5rem;
}
</style>
