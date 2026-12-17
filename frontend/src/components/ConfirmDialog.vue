<script setup>
import { confirmState, settleConfirm } from '../lib/confirm.js'
</script>

<template>
  <cds-modal
    :open="confirmState.open || null"
    size="xs"
    :alert="confirmState.danger || null"
    prevent-close-on-click-outside
    @cds-modal-closed="settleConfirm(false)"
  >
    <cds-modal-header>
      <cds-modal-close-button></cds-modal-close-button>
      <cds-modal-label v-if="confirmState.label">{{ confirmState.label }}</cds-modal-label>
      <cds-modal-heading>{{ confirmState.title }}</cds-modal-heading>
    </cds-modal-header>
    <cds-modal-body v-if="confirmState.body"><p>{{ confirmState.body }}</p></cds-modal-body>
    <cds-modal-footer>
      <cds-modal-footer-button kind="secondary" @click="settleConfirm(false)">{{ confirmState.cancelText }}</cds-modal-footer-button>
      <cds-modal-footer-button :kind="confirmState.danger ? 'danger' : 'primary'" @click="settleConfirm(true)">{{ confirmState.confirmText }}</cds-modal-footer-button>
    </cds-modal-footer>
  </cds-modal>
</template>
