<script setup>
// Short messages in the corner (store.toasts). A popover, so that they are also seen above an open dialog;
// only while there are any (see AppModal.vue).
import { nextTick, ref, watch } from 'vue'
import { connection } from '../lib/connection.js'
import { store } from '../lib/store.js'

const box = ref(null)
watch(() => store.toasts.length, async (now, before) => {
  await nextTick()
  if (now <= before && now) return
  if (box.value.matches(':popover-open')) box.value.hidePopover()
  if (!now) return box.value.removeAttribute('popover')
  box.value.popover = 'manual'
  box.value.showPopover() // again for each new one: the last shown lies on top
})
</script>

<template>
  <div ref="box" class="toasts" :class="{ raised: connection.lost }" aria-live="polite">
    <div v-for="t in store.toasts" :key="t.id" class="toast" :class="`tone-${t.kind}`" role="status">
      <strong>{{ t.title }}</strong>{{ t.subtitle }}
    </div>
  </div>
</template>

<style scoped>
.toasts {
  position: fixed;
  inset: auto 1rem 1rem auto;
  width: min(20rem, 100vw - 2rem);
  background: none;
  overflow: visible;
}
@media (width < 64rem) {
  .raised {
    bottom: 5rem; /* above the notice of a lost connection */
  }
}
.toast {
  box-shadow: var(--shadow-float);
  + .toast {
    margin-top: 0.5rem;
  }
}
</style>
