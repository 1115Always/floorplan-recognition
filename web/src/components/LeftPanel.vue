<script setup lang="ts">
import { computed, ref } from 'vue'
import type { FileInfo, RecognizeResponse, ScaleMode } from '../types'

const props = defineProps<{
  fileInfo: FileInfo | null
  imageUrl: string
  scaleMode: ScaleMode
  scaleValue: string
  lineLength: string
  pixelDistance: number | null
  loading: boolean
  result: RecognizeResponse | null
}>()

const emit = defineEmits<{
  (e: 'update:scaleMode', value: ScaleMode): void
  (e: 'update:scaleValue', value: string): void
  (e: 'update:lineLength', value: string): void
  (e: 'pick-file', file: File): void
  (e: 'clear-file'): void
  (e: 'recognize'): void
  (e: 'redraw-line'): void
}>()

const fileInput = ref<HTMLInputElement | null>(null)

function triggerPick() {
  fileInput.value?.click()
}

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) emit('pick-file', file)
  input.value = ''
}

const scaleModes: { key: ScaleMode; label: string }[] = [
  { key: 'none', label: '不设置' },
  { key: 'input', label: '直接输入' },
  { key: 'line', label: '画线标注' },
]

const computedScale = computed<number | null>(() => {
  const length = Number(props.lineLength)
  if (props.scaleMode !== 'line' || !props.pixelDistance || props.pixelDistance <= 0) return null
  if (!Number.isFinite(length) || length <= 0) return null
  return (length * 1000) / props.pixelDistance
})

const fileSizeLabel = computed(() => {
  if (!props.fileInfo) return ''
  const bytes = props.fileInfo.size
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
})

const canRecognize = computed(() => !!props.fileInfo && !props.loading)

const elapsedDisplay = computed(() => {
  if (!props.result) return null
  const ms = props.result.elapsedMs
  if (ms < 1000) return { value: String(ms), unit: 'ms' }
  return { value: (ms / 1000).toFixed(2), unit: 's' }
})

const requestShortId = computed(() => {
  const id = props.result?.requestId
  if (!id) return ''
  return id.length > 10 ? `${id.slice(0, 4)}…${id.slice(-4)}` : id
})

function onScaleInput(event: Event) {
  emit('update:scaleValue', (event.target as HTMLInputElement).value)
}

function onLengthInput(event: Event) {
  emit('update:lineLength', (event.target as HTMLInputElement).value)
}
</script>

<template>
  <aside class="sidebar left">
    <section class="section">
      <div class="section-head">
        <span class="section-title">当前图片</span>
        <button v-if="fileInfo" class="link-quiet" @click="triggerPick">更换</button>
      </div>
      <input
        ref="fileInput"
        type="file"
        accept="image/png,image/jpeg,image/bmp,image/webp"
        style="display: none"
        @change="onFileChange"
      />

      <div v-if="!fileInfo" class="upload-empty" role="button" tabindex="0" @click="triggerPick" @keydown.enter="triggerPick">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
          <rect x="3" y="3" width="18" height="18" rx="3" />
          <path d="M3 15.5 8 11l4 3.5 3-2.5 6 5" />
          <circle cx="8.5" cy="7.5" r="1.5" />
        </svg>
        <strong>选择一张平面图</strong>
        <span>点击选择，或把图片拖到画布</span>
      </div>

      <div v-else class="file-card">
        <div class="file-thumb">
          <img v-if="imageUrl" :src="imageUrl" alt="" />
        </div>
        <div class="file-meta">
          <div class="file-name" :title="fileInfo.name">{{ fileInfo.name }}</div>
          <div class="file-sub mono">
            {{ fileInfo.width }} × {{ fileInfo.height }} · {{ fileSizeLabel }}
          </div>
        </div>
        <button class="icon-btn" title="移除图片" @click="$emit('clear-file')">
          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
            <path d="M4 4l8 8M12 4l-8 8" />
          </svg>
        </button>
      </div>
      <div class="hint">支持 PNG / JPG / BMP / WEBP，单边不超过 8000 px</div>
    </section>

    <section class="section">
      <div class="section-head">
        <span class="section-title">比例尺</span>
      </div>
      <div class="segmented" role="tablist" aria-label="比例尺设置方式">
        <button
          v-for="mode in scaleModes"
          :key="mode.key"
          :class="{ active: scaleMode === mode.key }"
          :aria-selected="scaleMode === mode.key"
          role="tab"
          @click="$emit('update:scaleMode', mode.key)"
        >
          {{ mode.label }}
        </button>
      </div>

      <template v-if="scaleMode === 'input'">
        <div class="field">
          <div class="field-label">每像素物理长度 <span>mm / px</span></div>
          <div class="input-wrap">
            <input
              :value="scaleValue"
              type="text"
              inputmode="decimal"
              placeholder="例如 7.5"
              aria-label="比例尺 mm/px"
              @input="onScaleInput"
            />
            <span class="input-suffix">mm/px</span>
          </div>
        </div>
        <div class="hint">已知比例尺时直接填写；留空则只输出像素坐标，不换算毫米值。</div>
      </template>

      <template v-else-if="scaleMode === 'line'">
        <div class="field">
          <div class="field-label">标注线实际长度 <span>米</span></div>
          <div class="input-wrap">
            <input
              :value="lineLength"
              type="text"
              inputmode="decimal"
              placeholder="例如 3.600"
              aria-label="标注线实际长度，米"
              @input="onLengthInput"
            />
            <span class="input-suffix">m</span>
          </div>
        </div>
        <div class="formula-chip" :class="{ pending: computedScale === null }">
          <span>
            像素距离
            <span class="mono">{{ pixelDistance !== null ? `${Math.round(pixelDistance)} px` : '未画线' }}</span>
          </span>
          <strong>{{ computedScale !== null ? `= ${computedScale.toFixed(2)} mm/px` : '待填写' }}</strong>
        </div>
        <div class="hint">
          在画布上用「画标注线」工具拖拽一条已知长度的线段。
          <button class="link-quiet" :disabled="!fileInfo" @click="$emit('redraw-line')">重新画线</button>
        </div>
      </template>

      <template v-else>
        <div class="hint" style="margin-top: 12px">不设置比例尺时只输出像素坐标，墙厚与坐标不换算为毫米。</div>
      </template>

      <button class="primary-btn" :class="{ loading }" :disabled="!canRecognize" @click="$emit('recognize')">
        <svg v-if="loading" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round">
          <path d="M8 2.5a5.5 5.5 0 1 0 5.5 5.5" />
        </svg>
        <svg v-else viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
          <path d="M2.5 8.5 6 12l7.5-8" />
        </svg>
        {{ loading ? '识别中…' : '开始识别' }}
        <kbd v-if="!loading">⌘ ↵</kbd>
      </button>
    </section>

    <section class="section">
      <div class="section-head">
        <span class="section-title">上次识别结果</span>
        <span v-if="result" class="mono" style="color: var(--muted)">{{ requestShortId }}</span>
      </div>
      <div class="summary">
        <div class="summary-cell">
          <div class="k">耗时</div>
          <div v-if="elapsedDisplay" class="v">{{ elapsedDisplay.value }}<small>{{ elapsedDisplay.unit }}</small></div>
          <div v-else class="v empty">—</div>
        </div>
        <div class="summary-cell">
          <div class="k">墙体线段</div>
          <div v-if="result" class="v">{{ result.walls.length }}<small>条</small></div>
          <div v-else class="v empty">—</div>
        </div>
        <div class="summary-cell">
          <div class="k">外轮廓</div>
          <div v-if="result" class="v" :class="{ ok: !!result.contour, empty: !result.contour }">
            {{ result.contour ? '已闭合' : '未识别' }}
          </div>
          <div v-else class="v empty">—</div>
        </div>
        <div class="summary-cell">
          <div class="k">比例尺</div>
          <div v-if="result && result.scale !== null" class="v">
            {{ result.scale.toFixed(2) }}<small>mm/px</small>
          </div>
          <div v-else class="v empty">—</div>
        </div>
      </div>
    </section>
  </aside>
</template>
