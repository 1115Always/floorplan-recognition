<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { AppError, Layers, RecognizeResponse } from '../types'

const props = defineProps<{
  result: RecognizeResponse | null
  error: AppError | null
  layers: Layers
}>()

const emit = defineEmits<{
  (e: 'update:layers', value: Layers): void
}>()

const tab = ref<'result' | 'layers'>('result')
const expanded = ref(false)

watch(
  () => props.result,
  () => {
    expanded.value = false
  },
)

const walls = computed(() => props.result?.walls ?? [])
const visibleWalls = computed(() => (expanded.value ? walls.value : walls.value.slice(0, 7)))
const hiddenCount = computed(() => Math.max(0, walls.value.length - 7))
const contourPoints = computed(() => props.result?.contour?.polygon.length ?? 0)

const layerDefs: { key: keyof Layers; name: string; swatch: string; swatchClass?: string }[] = [
  { key: 'base', name: '原图底图', swatch: '#232e3b' },
  { key: 'walls', name: '识别墙体', swatch: 'var(--wall)', swatchClass: 'line' },
  { key: 'contour', name: '外轮廓', swatch: '', swatchClass: 'ghost' },
  { key: 'scaleLine', name: '比例尺标注', swatch: 'var(--scale)', swatchClass: 'line' },
]

function layerMeta(key: keyof Layers): string {
  if (key === 'base') return props.result ? `${props.result.imageSize.width} × ${props.result.imageSize.height}` : '—'
  if (key === 'walls') return props.result ? `${walls.value.length} 条` : '—'
  if (key === 'contour') return props.result?.contour ? `${contourPoints.value} 点` : '—'
  return props.result?.scale !== null && props.result ? `${props.result.scale.toFixed(2)} mm/px` : '—'
}

function toggleLayer(key: keyof Layers, event: Event) {
  const checked = (event.target as HTMLInputElement).checked
  emit('update:layers', { ...props.layers, [key]: checked })
}

function wallIndex(i: number): string {
  return String(i + 1).padStart(2, '0')
}

function wallCoords(p1: [number, number], p2: [number, number]): string {
  return `(${Math.round(p1[0])},${Math.round(p1[1])}) → (${Math.round(p2[0])},${Math.round(p2[1])})`
}

function wallThickness(wall: { thicknessPx: number; thicknessMm: number | null }): string {
  const px = `${Number(wall.thicknessPx.toFixed(1))} px`
  if (wall.thicknessMm === null) return px
  return `${px} / ${Math.round(wall.thicknessMm)} mm`
}
</script>

<template>
  <aside class="sidebar right">
    <div class="tabs" role="tablist">
      <button class="tab" :class="{ active: tab === 'result' }" role="tab" :aria-selected="tab === 'result'" @click="tab = 'result'">
        识别结果 <span class="count">{{ walls.length }}</span>
      </button>
      <button class="tab" :class="{ active: tab === 'layers' }" role="tab" :aria-selected="tab === 'layers'" @click="tab = 'layers'">
        图层
      </button>
    </div>

    <div v-if="tab === 'result'" class="side-body">
      <div v-if="error" class="notice error" style="margin-bottom: 12px">
        <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
          <circle cx="8" cy="8" r="6" />
          <path d="M8 5v3.6M8 11v.1" />
        </svg>
        <span>
          <strong>[{{ error.code }}]</strong> {{ error.message }}
        </span>
      </div>

      <div v-for="(w, i) in result?.warnings ?? []" :key="i" class="notice" style="margin-bottom: 12px">
        <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
          <path d="M8 2.2 14 13H2z" />
          <path d="M8 6.5v3.2M8 11.4v.1" />
        </svg>
        <span>{{ w }}</span>
      </div>

      <div v-if="!result && !error" class="side-empty">
        <strong>还没有识别结果</strong>
        选择图片并设置比例尺后，点击左侧「开始识别」。
      </div>

      <template v-if="result">
        <div class="group-title">
          <h4>外轮廓</h4>
          <span class="meta">{{ result.contour ? `${contourPoints} 个顶点` : '未检测到' }}</span>
        </div>
        <div class="contour-row">
          <span class="name">闭合多边形</span>
          <span class="meta">{{ result.contour ? (contourPoints >= 3 ? '已闭合' : '顶点不足') : '—' }}</span>
        </div>

        <div class="group-title">
          <h4>墙体列表</h4>
          <span class="meta">共 {{ walls.length }} 条</span>
        </div>
        <div v-if="walls.length === 0" class="side-empty">
          <strong>未识别到墙体线段</strong>
          M1 管线接入后，这里会显示识别出的墙体坐标与厚度。
        </div>
        <div v-else class="wall-list">
          <div v-for="(wall, i) in visibleWalls" :key="wall.id" class="wall-item">
            <span class="wall-idx">{{ wallIndex(i) }}</span>
            <span class="wall-coords" :title="wallCoords(wall.p1, wall.p2)">
              {{ wallCoords(wall.p1, wall.p2) }}
            </span>
            <span class="wall-thick">{{ wallThickness(wall) }}</span>
          </div>
          <button v-if="hiddenCount > 0" class="more-row" @click="expanded = !expanded">
            {{ expanded ? '收起' : `展开其余 ${hiddenCount} 条` }}
          </button>
        </div>
      </template>
    </div>

    <div v-else class="side-body">
      <div class="group-title">
        <h4>图层管理</h4>
        <span class="meta">显示 / 隐藏</span>
      </div>
      <div class="layer-group">
        <div v-for="def in layerDefs" :key="def.key" class="layer-row">
          <span
            class="swatch"
            :class="def.swatchClass"
            :style="def.swatch ? { background: def.swatch } : undefined"
          ></span>
          <span class="name">{{ def.name }}</span>
          <span class="meta">{{ layerMeta(def.key) }}</span>
          <label class="switch">
            <input type="checkbox" :checked="layers[def.key]" @change="toggleLayer(def.key, $event)" />
            <span></span>
          </label>
        </div>
      </div>
      <div class="hint" style="margin-top: 12px">
        「原图底图」关闭后只保留识别叠加层，便于检查墙体与轮廓的贴合情况。
      </div>
    </div>
  </aside>
</template>
