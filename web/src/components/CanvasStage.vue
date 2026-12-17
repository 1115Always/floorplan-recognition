<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Konva from 'konva'
import type { ActiveTool, Layers, RecognizeResponse, ScaleLinePoints } from '../types'

const props = defineProps<{
  imageUrl: string
  result: RecognizeResponse | null
  scaleLine: ScaleLinePoints | null
  scaleLineLabel: string
  activeTool: ActiveTool
  layers: Layers
}>()

const emit = defineEmits<{
  (e: 'update:activeTool', value: ActiveTool): void
  (e: 'draw-line', line: ScaleLinePoints): void
}>()

const WALL_COLOR = '#e2544c'
const CONTOUR_COLOR = '#1d5fd0'
const SCALE_COLOR = '#d98a1c'
const SCALE_TEXT_COLOR = '#8a5a12'
const SCALE_BG = '#fff7ec'
const SCALE_BORDER = '#f0d4a8'

type Pt = [number, number]

const hostRef = ref<HTMLDivElement | null>(null)
const imgDims = ref<{ w: number; h: number } | null>(null)
const zoomFactor = ref(1)
const pointer = ref<{ x: number; y: number } | null>(null)

let stage: Konva.Stage | null = null
let layer: Konva.Layer | null = null
let imageObj: HTMLImageElement | null = null
let resizeObserver: ResizeObserver | null = null
let fitScale = 1
let containerW = 0
let containerH = 0
let drawing: { start: Pt; end: Pt } | null = null

const zoomPercent = computed(() => Math.round(zoomFactor.value * 100))
const hasImage = computed(() => !!props.imageUrl && !!imgDims.value)

function currentScale(): number {
  return fitScale * zoomFactor.value
}

function offsets(s: number): { ox: number; oy: number } {
  const dims = imgDims.value
  if (!dims) return { ox: 0, oy: 0 }
  return {
    ox: (containerW - dims.w * s) / 2,
    oy: (containerH - dims.h * s) / 2,
  }
}

function computeFit(): void {
  const dims = imgDims.value
  if (!dims || containerW < 1 || containerH < 1) return
  const fit = Math.min(containerW / dims.w, containerH / dims.h) * 0.9
  fitScale = Number.isFinite(fit) && fit > 0 ? fit : 1
}

function toImagePos(): Pt | null {
  if (!stage || !imgDims.value) return null
  const pos = stage.getRelativePointerPosition()
  if (!pos) return null
  const s = currentScale()
  const { ox, oy } = offsets(s)
  return [(pos.x - ox) / s, (pos.y - oy) / s]
}

function inBounds(p: Pt): boolean {
  const dims = imgDims.value
  if (!dims) return false
  return p[0] >= 0 && p[0] <= dims.w && p[1] >= 0 && p[1] <= dims.h
}

function clampToBounds(p: Pt): Pt {
  const dims = imgDims.value
  if (!dims) return p
  return [Math.min(Math.max(p[0], 0), dims.w), Math.min(Math.max(p[1], 0), dims.h)]
}

function drawScaleLine(line: ScaleLinePoints, s: number, ox: number, oy: number): void {
  if (!layer) return
  const ax = line.p1[0] * s + ox
  const ay = line.p1[1] * s + oy
  const bx = line.p2[0] * s + ox
  const by = line.p2[1] * s + oy
  const g = new Konva.Group()
  g.add(
    new Konva.Line({
      points: [ax, ay, bx, by],
      stroke: SCALE_COLOR,
      strokeWidth: 1.8,
      dash: [6, 4],
    }),
  )
  for (const [x, y] of [
    [ax, ay],
    [bx, by],
  ] as Pt[]) {
    g.add(new Konva.Circle({ x, y, radius: 3.5, fill: SCALE_COLOR }))
  }
  const text = new Konva.Text({
    text: props.scaleLineLabel,
    fontSize: 11.5,
    fontFamily: 'ui-monospace, Consolas, monospace',
    fill: SCALE_TEXT_COLOR,
  })
  const tw = text.width()
  const th = text.height()
  const mx = (ax + bx) / 2
  const my = (ay + by) / 2
  const bg = new Konva.Rect({
    x: mx - tw / 2 - 8,
    y: my - th - 16,
    width: tw + 16,
    height: th + 8,
    fill: SCALE_BG,
    stroke: SCALE_BORDER,
    cornerRadius: 5,
  })
  text.position({ x: mx - tw / 2, y: my - th - 12 })
  g.add(bg)
  g.add(text)
  layer.add(g)
}

function drawPreview(s: number, ox: number, oy: number): void {
  if (!drawing || !layer) return
  const ax = drawing.start[0] * s + ox
  const ay = drawing.start[1] * s + oy
  const bx = drawing.end[0] * s + ox
  const by = drawing.end[1] * s + oy
  layer.add(
    new Konva.Line({
      points: [ax, ay, bx, by],
      stroke: SCALE_COLOR,
      strokeWidth: 1.6,
      dash: [4, 4],
      opacity: 0.85,
    }),
  )
}

function render(): void {
  if (!layer || !stage) return
  layer.destroyChildren()
  const dims = imgDims.value
  if (!imageObj || !dims) {
    layer.draw()
    return
  }
  const s = currentScale()
  const { ox, oy } = offsets(s)

  if (props.layers.base) {
    layer.add(
      new Konva.Image({
        image: imageObj,
        x: ox,
        y: oy,
        width: dims.w * s,
        height: dims.h * s,
      }),
    )
  }

  if (props.result) {
    if (props.layers.walls && props.result.walls.length > 0) {
      const wallsGroup = new Konva.Group()
      for (const wall of props.result.walls) {
        wallsGroup.add(
          new Konva.Line({
            points: [wall.p1[0] * s + ox, wall.p1[1] * s + oy, wall.p2[0] * s + ox, wall.p2[1] * s + oy],
            stroke: WALL_COLOR,
            strokeWidth: Math.max(2, wall.thicknessPx * s),
            opacity: 0.55,
            lineCap: 'square',
          }),
        )
      }
      layer.add(wallsGroup)
    }
    const contour = props.result.contour
    if (props.layers.contour && contour && contour.polygon.length >= 3) {
      layer.add(
        new Konva.Line({
          points: contour.polygon.flatMap(([x, y]) => [x * s + ox, y * s + oy]),
          closed: true,
          stroke: CONTOUR_COLOR,
          strokeWidth: 2,
          dash: [7, 5],
        }),
      )
    }
  }

  if (props.layers.scaleLine && props.scaleLine) {
    drawScaleLine(props.scaleLine, s, ox, oy)
  }
  if (drawing) {
    drawPreview(s, ox, oy)
  }
  layer.draw()
}

function syncStageState(): void {
  if (!stage) return
  stage.draggable(props.activeTool === 'select' && !!imageObj)
  const container = stage.container()
  container.style.cursor = props.activeTool === 'line' && imageObj ? 'crosshair' : 'grab'
}

function loadImage(url: string): void {
  imageObj = null
  imgDims.value = null
  drawing = null
  pointer.value = null
  if (!url) {
    syncStageState()
    render()
    return
  }
  const img = new Image()
  img.onload = () => {
    if (props.imageUrl !== url) return
    imageObj = img
    imgDims.value = { w: img.naturalWidth, h: img.naturalHeight }
    zoomFactor.value = 1
    stage?.position({ x: 0, y: 0 })
    computeFit()
    syncStageState()
    render()
  }
  img.onerror = () => {
    if (props.imageUrl !== url) return
    imageObj = null
    imgDims.value = null
    render()
  }
  img.src = url
}

function onPointerDown(): void {
  if (props.activeTool !== 'line' || !imageObj || !imgDims.value) return
  const p = toImagePos()
  if (!p || !inBounds(p)) return
  drawing = { start: p, end: p }
  render()
}

function onPointerMove(): void {
  const p = toImagePos()
  if (p) {
    pointer.value = { x: Math.round(p[0]), y: Math.round(p[1]) }
  } else {
    pointer.value = null
  }
  if (drawing && p) {
    drawing.end = clampToBounds(p)
    render()
  }
}

function onPointerUp(): void {
  if (!drawing) return
  const end = clampToBounds(toImagePos() ?? drawing.end)
  const start = drawing.start
  drawing = null
  const dist = Math.hypot(end[0] - start[0], end[1] - start[1])
  if (dist >= 3) {
    emit('draw-line', { p1: start, p2: end })
  }
  render()
}

function onPointerLeave(): void {
  pointer.value = null
  if (drawing) {
    drawing = null
    render()
  }
}

function onResize(): void {
  if (!hostRef.value || !stage) return
  const rect = hostRef.value.getBoundingClientRect()
  containerW = Math.max(1, Math.round(rect.width))
  containerH = Math.max(1, Math.round(rect.height))
  stage.size({ width: containerW, height: containerH })
  computeFit()
  render()
}

function stepZoom(delta: number): void {
  const next = Math.min(2.5, Math.max(0.5, Number((zoomFactor.value + delta).toFixed(2))))
  zoomFactor.value = next
  render()
}

function zoomFit(): void {
  zoomFactor.value = 1
  stage?.position({ x: 0, y: 0 })
  render()
}

function selectTool(tool: ActiveTool): void {
  if (tool === 'line' && !hasImage.value) return
  emit('update:activeTool', tool)
}

const badge = computed(() => {
  if (!hasImage.value) return null
  if (props.activeTool === 'line') {
    return { kind: 'tool-line', text: '画线模式 · 在图上拖拽一条已知长度的线段' }
  }
  if (props.result) {
    const contourText = props.result.contour ? '轮廓 1 个' : '轮廓无'
    return {
      kind: '',
      html: `识别结果已叠加 · <b>${props.result.walls.length} 条墙体</b> · ${contourText}`,
    }
  }
  return { kind: 'muted', text: '图片已就绪 · 点击「开始识别」' }
})

onMounted(() => {
  const host = hostRef.value
  if (!host) return
  containerW = Math.max(1, host.clientWidth)
  containerH = Math.max(1, host.clientHeight)
  stage = new Konva.Stage({
    container: host,
    width: containerW,
    height: containerH,
  })
  layer = new Konva.Layer()
  stage.add(layer)
  stage.on('mousedown touchstart', onPointerDown)
  stage.on('mousemove touchmove', onPointerMove)
  stage.on('mouseup touchend', onPointerUp)
  host.addEventListener('pointerleave', onPointerLeave)
  resizeObserver = new ResizeObserver(onResize)
  resizeObserver.observe(host)
  syncStageState()
  if (props.imageUrl) loadImage(props.imageUrl)
  render()
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  resizeObserver = null
  hostRef.value?.removeEventListener('pointerleave', onPointerLeave)
  stage?.destroy()
  stage = null
  layer = null
})

watch(() => props.imageUrl, (url) => loadImage(url))
watch(
  () => [props.result, props.scaleLine, props.scaleLineLabel, props.layers],
  render,
  { deep: true },
)
watch(
  () => props.activeTool,
  () => {
    syncStageState()
    render()
  },
)
</script>

<template>
  <div class="canvas-col">
    <div class="canvas-stage">
      <div ref="hostRef" class="konva-host"></div>

      <div class="float-toolbar" role="toolbar" aria-label="画布工具">
        <button
          class="tool"
          :class="{ active: activeTool === 'select' }"
          title="选择 / 平移"
          :aria-pressed="activeTool === 'select'"
          @click="selectTool('select')"
        >
          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round">
            <path d="M3 2.5 12.5 7 8 8.6 6.4 13z" />
          </svg>
        </button>
        <span class="tool-sep"></span>
        <button
          class="tool"
          :class="{ active: activeTool === 'line' }"
          title="画比例尺标注线"
          :disabled="!hasImage"
          :aria-pressed="activeTool === 'line'"
          @click="selectTool('line')"
        >
          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
            <path d="M2.5 13 13 2.5" />
            <circle cx="2.5" cy="13" r="1.5" fill="currentColor" />
            <circle cx="13" cy="2.5" r="1.5" fill="currentColor" />
          </svg>
        </button>
        <button class="tool" title="画墙段 · 标注功能 M2 开放" disabled>
          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
            <path d="M3 12.5 13 3.5" />
            <path d="M2.5 10.5 5.5 13.5M10.5 2.5 13.5 5.5" />
          </svg>
        </button>
        <button class="tool" title="画外轮廓 · 标注功能 M2 开放" disabled>
          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round">
            <path d="M3 4.5 8 2l5 3v6l-5 3-5-3z" />
          </svg>
        </button>
        <button class="tool" title="擦除 · 标注功能 M2 开放" disabled>
          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
            <path d="M6.2 12.5H13M2.7 9.8 8.6 3.9a1.2 1.2 0 0 1 1.7 0l2 2a1.2 1.2 0 0 1 0 1.7l-4.5 4.5H4.4L2.7 10.4a.5.5 0 0 1 0-.6z" />
          </svg>
        </button>
      </div>

      <div v-if="badge" class="canvas-badge" :class="badge.kind">
        <span class="dot"></span>
        <span v-if="badge.html" v-html="badge.html"></span>
        <template v-else>{{ badge.text }}</template>
      </div>

      <div v-if="!hasImage" class="canvas-empty">
        <div class="canvas-empty-inner">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">
            <path d="M3 3h18v18H3z" />
            <path d="M9 3v7M3 14h6M9 14v7M9 12h12" />
          </svg>
          <strong>还没有载入平面图</strong>
          <span>在左侧选择一张图片开始</span>
        </div>
      </div>

      <div class="zoom-box">
        <button class="tool" title="缩小" @click="stepZoom(-0.1)">
          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round">
            <path d="M3.5 8h9" />
          </svg>
        </button>
        <span class="zoom-val">{{ zoomPercent }}%</span>
        <button class="tool" title="放大" @click="stepZoom(0.1)">
          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round">
            <path d="M8 3.5v9M3.5 8h9" />
          </svg>
        </button>
        <span class="tool-sep"></span>
        <button class="tool" title="适应屏幕" @click="zoomFit">
          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
            <path d="M2.5 6V2.5H6M10 2.5h3.5V6M13.5 10v3.5H10M6 13.5H2.5V10" />
          </svg>
        </button>
      </div>
    </div>

    <footer class="statusbar">
      <span>x <b>{{ pointer ? pointer.x : '—' }}</b> · y <b>{{ pointer ? pointer.y : '—' }}</b></span>
      <span class="sep"></span>
      <span>缩放 <b>{{ zoomPercent }}%</b></span>
      <span class="sep"></span>
      <span>原图 <b>{{ imgDims ? `${imgDims.w} × ${imgDims.h}` : '—' }}</b></span>
      <span class="sep"></span>
      <span>处理尺寸 <b>{{ result ? `${result.workingSize.width} × ${result.workingSize.height}` : '—' }}</b></span>
      <span class="spacer"></span>
      <span>识别耗时 <b>{{ result ? `${result.elapsedMs} ms` : '—' }}</b></span>
      <span class="sep"></span>
      <span>坐标：原图像素 · 原点左上</span>
    </footer>
  </div>
</template>
