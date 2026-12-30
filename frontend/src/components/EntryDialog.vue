<script setup>
// The dialog an entry is read and edited in, over the word list. It is open for as long as it is
// there: whoever shows it takes it away on `close`. `still`: no movement on opening, for an address
// opened directly. `keep`: a click outside does not close it (there is something to lose).
import { onBeforeUnmount, onMounted, provide, ref } from 'vue'

const props = defineProps({ label: { type: String, required: true }, still: Boolean, keep: Boolean })
const emit = defineEmits(['close'])

const dialog = ref(null)
provide('floating-place', dialog) // lists that open in it have to be inside it

const show = () => {
  if (dialog.value.open) return
  dialog.value.showModal()
  dialog.value.focus() // not the first button in it
}
onMounted(show)
let leaving = false
onBeforeUnmount(() => {
  leaving = true
  dialog.value.close() // gives the focus back
})
const ask = () => emit('close')
const onOutside = () => { if (!props.keep) ask() }
// Esc is taken here already, before the browser makes a `cancel` of it, which it lets a page refuse
// only once: whoever shows the dialog may ask first and leave it open. (Not from a dialog over this one.)
function onEsc(e) {
  if (e.defaultPrevented || e.target.closest('dialog') !== dialog.value) return
  e.preventDefault()
  if (!e.repeat) ask()
}
// if the browser closes it all the same (a second `cancel`), it is shown again
const onClosed = () => { if (!leaving) show() }

defineExpose({ toTop: () => dialog.value?.scrollTo(0, 0) })
</script>

<template>
  <!-- (the editor looks for .panel, which scrolls) -->
  <dialog ref="dialog" class="panel" :class="{ still }" :aria-label="label" tabindex="-1" @cancel.self.prevent="ask" @close.self="onClosed" @keydown.esc="onEsc" @pointerdown.self="onOutside">
    <!-- fills the dialog, so that only a click outside it lands on the dialog itself -->
    <div class="inside"><slot /></div>
  </dialog>
</template>

<style scoped>
/* It hangs from the top and grows downwards: its head stays where it is while the rest loads. */
.panel {
  margin: 4.5dvh auto auto;
  width: min(100% - 3rem, 60rem);
  max-height: 91dvh;
  overflow: auto;
  overscroll-behavior: contain;
  scroll-padding-bottom: 0.5rem; /* room for the outline of what the keyboard comes to */
  scrollbar-width: thin;
  border-radius: 2rem;
  background: var(--color-raised);
  color: var(--color-ink);
  box-shadow: var(--shadow-float);
  outline: 0;
  transition: opacity 0.2s, translate 0.25s var(--ease-out);

  &::backdrop {
    background: var(--color-scrim);
    transition: opacity 0.2s;
  }
  &.still,
  &.still::backdrop {
    transition: none;
  }
  @starting-style {
    opacity: 0;
    translate: 0 1rem;
    &::backdrop { opacity: 0; }
  }
}
.inside {
  min-height: 24rem;
}
@media (max-width: 640px) {
  .panel {
    margin: 0;
    width: 100%;
    max-width: none;
    height: 100dvh;
    max-height: none;
    border-radius: 0;
  }
  .inside { min-height: 100%; }
}
</style>
