<script setup lang="ts">
defineProps<{
  fileName: string
  online: boolean
  version: string
  canExport: boolean
}>()

defineEmits<{
  (e: 'export'): void
}>()
</script>

<template>
  <header class="topbar">
    <div class="brand">
      <div class="brand-mark" aria-hidden="true">
        <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
          <path d="M2 2h12v12H2z" stroke="#fff" stroke-width="1.6" />
          <path d="M7 2v6h7M2 10h5v4" stroke="#fff" stroke-width="1.6" />
        </svg>
      </div>
      <span class="brand-name">FPR Studio</span>
    </div>
    <div class="doc-crumb">
      <span>工作台</span>
      <span class="crumb-sep">/</span>
      <strong v-if="fileName">{{ fileName }}</strong>
      <span v-else>未选择图片</span>
    </div>
    <div class="topbar-right">
      <span class="status-pill" :class="{ offline: !online }">
        <i></i>{{ online ? `服务在线 · v${version}` : '服务离线' }}
      </span>
      <button class="btn" :disabled="!canExport" title="导出识别结果为 JSON" @click="$emit('export')">
        <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
          <path d="M8 2v8m0 0 3-3m-3 3L5 7M2.5 12.5h11" />
        </svg>
        导出 JSON
      </button>
      <div class="avatar" title="本地用户">0252</div>
    </div>
  </header>
</template>
