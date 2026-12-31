<script setup>
// Pinned to the bottom of the window for as long as the backend cannot be reached (lib/connection.js).
// A popover, so that it is also seen above an open dialog; only while shown (see AppModal.vue).
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { connection } from '../lib/connection.js'

const box = ref(null)
function sync() {
  if (box.value.matches(':popover-open')) box.value.hidePopover()
  if (!connection.lost) return box.value.removeAttribute('popover')
  box.value.popover = 'manual'
  box.value.showPopover()
}
// a dialog opened later would cover it: shown again, it lies on top
const onToggle = (e) => { if (connection.lost && e.newState === 'open' && e.target.matches('dialog')) sync() }

watch(() => connection.lost, sync, { flush: 'post' })
onMounted(() => {
  sync()
  document.addEventListener('toggle', onToggle, true)
})
onBeforeUnmount(() => document.removeEventListener('toggle', onToggle, true))
</script>

<template>
  <div ref="box" class="connection" role="status">
    <div v-if="connection.lost" class="toast tone-warning">
      <span class="spinner" aria-hidden="true"></span>
      <span><strong>Connection lost.</strong> Trying to reconnect…</span>
    </div>
  </div>
</template>

<style scoped>
.connection {
  position: fixed;
  inset: auto 0 1rem;
  width: fit-content;
  max-width: calc(100vw - 2rem);
  margin-inline: auto;
  background: none;
  overflow: visible;
}
.toast {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  box-shadow: var(--shadow-float);

  strong {
    display: inline;
  }
}
.spinner {
  flex: none;
  border-top-color: var(--tone);
}
</style>
