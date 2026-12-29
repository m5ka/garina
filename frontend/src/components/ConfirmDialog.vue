<script setup>
import AppModal from './AppModal.vue'
import { confirmState, settleConfirm } from '../lib/confirm.js'
</script>

<template>
  <AppModal :open="!!confirmState.open" :label="confirmState.label" :title="confirmState.title || ''" sticky @close="settleConfirm(false)">
    <p v-if="confirmState.body">{{ confirmState.body }}</p>
    <template #footer>
      <button type="button" class="btn btn-secondary" @click="settleConfirm(false)">{{ confirmState.cancelText }}</button>
      <button type="button" class="btn btn-primary" :class="{ 'btn-danger': confirmState.danger }" @click="settleConfirm(true)">{{ confirmState.confirmText }}</button>
    </template>
  </AppModal>
</template>
