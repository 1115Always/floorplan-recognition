<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { message } from 'ant-design-vue'
import TopBar from './components/TopBar.vue'
import LeftPanel from './components/LeftPanel.vue'
import CanvasStage from './components/CanvasStage.vue'
import RightPanel from './components/RightPanel.vue'
import { ApiError, health, recognize } from './api/client'
import type {
  ActiveTool,
  AppError,
  FileInfo,
  Layers,
  RecognizeOptions,
  RecognizeResponse,
  ScaleLinePoints,
  ScaleMode,
} from './types'

const file = ref<File | null>(null)
const fileInfo = ref<FileInfo | null>(null)
const imageUrl = ref('')
const scaleMode = ref<ScaleMode>('none')
const scaleValue = ref('')
const lineLength = ref('')
const scaleLine = ref<ScaleLinePoints | null>(null)
const activeTool = ref<ActiveTool>('select')
const loading = ref(false)
const result = ref<RecognizeResponse | null>(null)
const error = ref<AppError | null>(null)
const layers = ref<Layers>({ base: true, walls: true, contour: true, scaleLine: true })
const serverOnline = ref(false)
const serverVersion = ref('')

const pixelDistance = computed<number | null>(() => {
  const line = scaleLine.value
  if (!line) return null
  return Math.hypot(line.p2[0] - line.p1[0], line.p2[1] - line.p1[1])
})

const scaleLineLabel = computed<string>(() => {
  if (!scaleLine.value) return ''
  if (scaleMode.value === 'line') {
    const len = Number(lineLength.value)
    if (Number.isFinite(len) && len > 0) {
      return `${Number(len.toFixed(2))} m`
    }
  }
  return `${Math.round(pixelDistance.value ?? 0)} px`
})

function resetRecognition() {
  result.value = null
  error.value = null
}

function pickFile(next: File) {
  if (!next.type.startsWith('image/')) {
    message.error('请选择图片文件（PNG / JPG / BMP / WEBP）')
    return
  }
  const url = URL.createObjectURL(next)
  const img = new Image()
  img.onload = () => {
    if (imageUrl.value) URL.revokeObjectURL(imageUrl.value)
    file.value = next
    fileInfo.value = {
      name: next.name,
      size: next.size,
      width: img.naturalWidth,
      height: img.naturalHeight,
    }
    imageUrl.value = url
    scaleLine.value = null
    activeTool.value = 'select'
    resetRecognition()
  }
  img.onerror = () => {
    URL.revokeObjectURL(url)
    message.error('无法读取该图片，请检查文件是否损坏')
  }
  img.src = url
}

function clearFile() {
  if (imageUrl.value) URL.revokeObjectURL(imageUrl.value)
  file.value = null
  fileInfo.value = null
  imageUrl.value = ''
  scaleLine.value = null
  activeTool.value = 'select'
  resetRecognition()
}

function onScaleModeChange(mode: ScaleMode) {
  scaleMode.value = mode
  if (mode === 'line') {
    if (fileInfo.value) activeTool.value = 'line'
  } else {
    activeTool.value = 'select'
  }
}

function onToolChange(tool: ActiveTool) {
  activeTool.value = tool
  if (tool === 'line' && scaleMode.value !== 'line') {
    scaleMode.value = 'line'
  }
}

function onDrawLine(line: ScaleLinePoints) {
  scaleLine.value = line
  activeTool.value = 'line'
}

function onRedrawLine() {
  if (fileInfo.value) activeTool.value = 'line'
}

function buildOptions(): RecognizeOptions | null | undefined {
  if (scaleMode.value === 'input') {
    const raw = scaleValue.value.trim()
    if (!raw) return undefined
    const value = Number(raw)
    if (!Number.isFinite(value) || value <= 0) {
      message.warning('比例尺需为大于 0 的数字（mm/px）')
      return null
    }
    return { scale: value }
  }
  if (scaleMode.value === 'line') {
    if (!scaleLine.value) {
      message.warning('请先在画布上用画线工具拖拽一条标注线')
      return null
    }
    const len = Number(lineLength.value.trim())
    if (!Number.isFinite(len) || len <= 0) {
      message.warning('请填写标注线的实际长度（米）')
      return null
    }
    return {
      scaleLine: {
        p1: scaleLine.value.p1,
        p2: scaleLine.value.p2,
        actualLengthM: len,
      },
    }
  }
  return undefined
}

async function onRecognize() {
  if (!file.value || loading.value) return
  const options = buildOptions()
  if (options === null) return
  loading.value = true
  error.value = null
  try {
    result.value = await recognize(file.value, options)
    message.success(`识别完成，耗时 ${result.value.elapsedMs} ms`)
  } catch (err) {
    const known = err instanceof ApiError
    const code = known ? err.code : 'UNKNOWN_ERROR'
    const text = err instanceof Error ? err.message : String(err)
    error.value = { code, message: text }
    message.error(known ? `[${code}] ${text}` : text)
  } finally {
    loading.value = false
  }
}

function onLayersChange(next: Layers) {
  layers.value = next
}

function onExport() {
  if (!result.value) return
  const blob = new Blob([JSON.stringify(result.value, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  const base = (fileInfo.value?.name ?? 'recognition').replace(/\.[^.]+$/, '')
  a.href = url
  a.download = `${base}-result.json`
  a.click()
  URL.revokeObjectURL(url)
}

function onDrop(event: DragEvent) {
  const dropped = event.dataTransfer?.files?.[0]
  if (dropped) pickFile(dropped)
}

function onKeydown(event: KeyboardEvent) {
  if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') {
    event.preventDefault()
    void onRecognize()
  }
}

onMounted(async () => {
  window.addEventListener('keydown', onKeydown)
  try {
    const res = await health()
    serverOnline.value = res.status === 'ok'
    serverVersion.value = res.version
  } catch {
    serverOnline.value = false
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  if (imageUrl.value) URL.revokeObjectURL(imageUrl.value)
})
</script>

<template>
  <div class="app" @dragover.prevent @drop.prevent="onDrop">
    <TopBar
      :file-name="fileInfo?.name ?? ''"
      :online="serverOnline"
      :version="serverVersion"
      :can-export="!!result"
      @export="onExport"
    />
    <div class="workspace">
      <LeftPanel
        :file-info="fileInfo"
        :image-url="imageUrl"
        :scale-mode="scaleMode"
        v-model:scale-value="scaleValue"
        v-model:line-length="lineLength"
        :pixel-distance="pixelDistance"
        :loading="loading"
        :result="result"
        @update:scale-mode="onScaleModeChange"
        @pick-file="pickFile"
        @clear-file="clearFile"
        @recognize="onRecognize"
        @redraw-line="onRedrawLine"
      />
      <CanvasStage
        :image-url="imageUrl"
        :result="result"
        :scale-line="scaleLine"
        :scale-line-label="scaleLineLabel"
        :active-tool="activeTool"
        :layers="layers"
        @update:active-tool="onToolChange"
        @draw-line="onDrawLine"
      />
      <RightPanel
        :result="result"
        :error="error"
        :layers="layers"
        @update:layers="onLayersChange"
      />
    </div>
  </div>
</template>
