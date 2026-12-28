<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'

import type { Picture } from '@/types'

const props = defineProps<{ pictures: Picture[] }>()
const open = defineModel<boolean>('open', { required: true })
const index = defineModel<number>('index', { required: true })

const MIN_SCALE = 1
const MAX_SCALE = 4
const ZOOM_STEP = 1.25
const DOUBLE_TAP_SCALE = 2.5

const current = computed(() => props.pictures[Math.min(index.value, props.pictures.length - 1)])

const stage = ref<HTMLElement | null>(null)
const image = ref<HTMLImageElement | null>(null)
const scale = ref(MIN_SCALE)
const translateX = ref(0)
const translateY = ref(0)
const dragging = ref(false)

const pointers = new Map<number, { x: number; y: number }>()
let dragStart = { x: 0, y: 0, translateX: 0, translateY: 0 }
let pinchStart: {
  distance: number
  scale: number
  translateX: number
  translateY: number
  midX: number
  midY: number
} | null = null

const zoomed = computed(() => scale.value > MIN_SCALE + 0.001)
const zoomPercent = computed(() => `${Math.round(scale.value * 100)}%`)
const imageStyle = computed(() => ({
  transform: `translate3d(${translateX.value}px, ${translateY.value}px, 0) scale(${scale.value})`,
  cursor: dragging.value ? 'grabbing' : zoomed.value ? 'grab' : 'zoom-in',
}))

function close() {
  open.value = false
}

function step(delta: number) {
  const count = props.pictures.length
  if (!count) return
  index.value = (index.value + delta + count) % count
}

function clampScale(value: number): number {
  return Math.min(MAX_SCALE, Math.max(MIN_SCALE, value))
}

function clampTranslation() {
  if (scale.value <= MIN_SCALE) {
    translateX.value = 0
    translateY.value = 0
    return
  }
  const container = stage.value
  const element = image.value
  if (!container || !element) return
  const rect = container.getBoundingClientRect()
  const maxX = Math.max(0, (element.offsetWidth * scale.value - rect.width) / 2)
  const maxY = Math.max(0, (element.offsetHeight * scale.value - rect.height) / 2)
  translateX.value = Math.min(maxX, Math.max(-maxX, translateX.value))
  translateY.value = Math.min(maxY, Math.max(-maxY, translateY.value))
}

function resetZoom() {
  scale.value = MIN_SCALE
  translateX.value = 0
  translateY.value = 0
  dragging.value = false
  pointers.clear()
  pinchStart = null
}

function zoomTo(nextScale: number, clientX?: number, clientY?: number) {
  const target = clampScale(nextScale)
  const previous = scale.value
  if (Math.abs(target - previous) < 0.001) return
  if (target <= MIN_SCALE) {
    resetZoom()
    return
  }
  const ratio = target / previous
  if (clientX !== undefined && clientY !== undefined && stage.value) {
    const rect = stage.value.getBoundingClientRect()
    const x = clientX - rect.left - rect.width / 2
    const y = clientY - rect.top - rect.height / 2
    translateX.value = x - (x - translateX.value) * ratio
    translateY.value = y - (y - translateY.value) * ratio
  } else {
    translateX.value *= ratio
    translateY.value *= ratio
  }
  scale.value = target
  clampTranslation()
}

function zoomBy(direction: number) {
  zoomTo(scale.value * (direction > 0 ? ZOOM_STEP : 1 / ZOOM_STEP))
}

function onWheel(event: WheelEvent) {
  if (!event.deltaY) return
  const factor = event.deltaY < 0 ? 1.15 : 1 / 1.15
  zoomTo(scale.value * factor, event.clientX, event.clientY)
}

function onDoubleClick(event: MouseEvent) {
  if (zoomed.value) resetZoom()
  else zoomTo(DOUBLE_TAP_SCALE, event.clientX, event.clientY)
}

function pointerDistance(a: { x: number; y: number }, b: { x: number; y: number }): number {
  return Math.hypot(a.x - b.x, a.y - b.y)
}

function pointerMidpoint(a: { x: number; y: number }, b: { x: number; y: number }) {
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }
}

function onPointerDown(event: PointerEvent) {
  if (event.pointerType === 'mouse' && event.button !== 0) return
  const element = image.value
  if (!element) return
  element.setPointerCapture(event.pointerId)
  pointers.set(event.pointerId, { x: event.clientX, y: event.clientY })
  if (pointers.size === 1) {
    if (zoomed.value) {
      dragging.value = true
      dragStart = {
        x: event.clientX,
        y: event.clientY,
        translateX: translateX.value,
        translateY: translateY.value,
      }
    }
  } else if (pointers.size === 2) {
    const [a, b] = [...pointers.values()]
    const mid = pointerMidpoint(a, b)
    dragging.value = false
    pinchStart = {
      distance: Math.max(1, pointerDistance(a, b)),
      scale: scale.value,
      translateX: translateX.value,
      translateY: translateY.value,
      midX: mid.x,
      midY: mid.y,
    }
  }
}

function onPointerMove(event: PointerEvent) {
  const point = pointers.get(event.pointerId)
  if (!point) return
  point.x = event.clientX
  point.y = event.clientY

  if (pointers.size === 2 && pinchStart && stage.value) {
    const [a, b] = [...pointers.values()]
    const mid = pointerMidpoint(a, b)
    const distance = Math.max(1, pointerDistance(a, b))
    const nextScale = clampScale(pinchStart.scale * (distance / pinchStart.distance))
    const rect = stage.value.getBoundingClientRect()
    const startX = pinchStart.midX - rect.left - rect.width / 2
    const startY = pinchStart.midY - rect.top - rect.height / 2
    const imageX = (startX - pinchStart.translateX) / pinchStart.scale
    const imageY = (startY - pinchStart.translateY) / pinchStart.scale
    const nextX = mid.x - rect.left - rect.width / 2
    const nextY = mid.y - rect.top - rect.height / 2
    scale.value = nextScale
    translateX.value = nextX - imageX * nextScale
    translateY.value = nextY - imageY * nextScale
    clampTranslation()
    return
  }

  if (dragging.value && pointers.size === 1) {
    translateX.value = dragStart.translateX + (event.clientX - dragStart.x)
    translateY.value = dragStart.translateY + (event.clientY - dragStart.y)
    clampTranslation()
  }
}

function onPointerUp(event: PointerEvent) {
  if (!pointers.has(event.pointerId)) return
  pointers.delete(event.pointerId)
  if (pointers.size < 2) pinchStart = null
  if (pointers.size === 1 && zoomed.value) {
    const [remaining] = [...pointers.values()]
    dragging.value = true
    dragStart = {
      x: remaining.x,
      y: remaining.y,
      translateX: translateX.value,
      translateY: translateY.value,
    }
  } else if (pointers.size === 0) {
    dragging.value = false
  }
}

function onBackdrop() {
  if (!zoomed.value) close()
}

function onKey(event: KeyboardEvent) {
  if (!open.value) return
  if (event.key === 'Escape') close()
  else if (event.key === 'ArrowRight') step(1)
  else if (event.key === 'ArrowLeft') step(-1)
  else if (event.key === '+' || event.key === '=') zoomBy(1)
  else if (event.key === '-' || event.key === '_') zoomBy(-1)
  else if (event.key === '0') resetZoom()
}

watch([open, index], resetZoom)

onMounted(() => {
  window.addEventListener('keydown', onKey)
  window.addEventListener('resize', clampTranslation)
})
onUnmounted(() => {
  window.removeEventListener('keydown', onKey)
  window.removeEventListener('resize', clampTranslation)
})
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div
        v-if="open && current"
        class="fixed inset-0 z-[70] flex flex-col bg-stone-900/92 backdrop-blur"
      >
        <div class="flex items-center justify-between gap-3 px-5 py-4 text-white/80">
          <span class="text-sm">{{ index + 1 }} / {{ pictures.length }}</span>
          <div class="flex items-center gap-2">
            <div class="flex items-center gap-0.5 rounded-full bg-white/10 p-1">
              <button
                type="button"
                class="grid h-8 w-8 place-items-center rounded-full text-lg transition hover:bg-white/15 disabled:opacity-35 disabled:hover:bg-transparent"
                aria-label="Verkleinern"
                :disabled="!zoomed"
                @click="zoomBy(-1)"
              >
                −
              </button>
              <button
                type="button"
                class="min-w-14 rounded-full px-2 py-1 text-xs tabular-nums transition hover:bg-white/15 disabled:hover:bg-transparent"
                aria-label="Zoom zurücksetzen"
                title="Zoom zurücksetzen"
                :disabled="!zoomed"
                @click="resetZoom"
              >
                {{ zoomPercent }}
              </button>
              <button
                type="button"
                class="grid h-8 w-8 place-items-center rounded-full text-lg transition hover:bg-white/15 disabled:opacity-35 disabled:hover:bg-transparent"
                aria-label="Vergrößern"
                :disabled="scale >= MAX_SCALE - 0.001"
                @click="zoomBy(1)"
              >
                ＋
              </button>
            </div>
            <button
              type="button"
              class="grid h-9 w-9 place-items-center rounded-full transition hover:bg-white/10"
              aria-label="Schliessen"
              @click="close"
            >
              ✕
            </button>
          </div>
        </div>
        <div
          ref="stage"
          class="relative flex flex-1 items-center justify-center overflow-hidden px-4"
          @click.self="onBackdrop"
          @wheel.prevent="onWheel"
        >
          <button
            type="button"
            class="absolute left-3 z-10 grid h-11 w-11 place-items-center rounded-full bg-white/10 text-2xl text-white transition hover:bg-white/20 sm:left-6"
            aria-label="Zurück"
            @click="step(-1)"
          >
            ‹
          </button>
          <img
            ref="image"
            :src="current.url"
            :alt="current.description || current.name"
            class="max-h-[74vh] max-w-full touch-none select-none rounded-2xl object-contain shadow-2xl will-change-transform"
            :style="imageStyle"
            draggable="false"
            @load="clampTranslation"
            @dragstart.prevent
            @dblclick="onDoubleClick"
            @pointerdown="onPointerDown"
            @pointermove="onPointerMove"
            @pointerup="onPointerUp"
            @pointercancel="onPointerUp"
            @lostpointercapture="onPointerUp"
          />
          <button
            type="button"
            class="absolute right-3 z-10 grid h-11 w-11 place-items-center rounded-full bg-white/10 text-2xl text-white transition hover:bg-white/20 sm:right-6"
            aria-label="Weiter"
            @click="step(1)"
          >
            ›
          </button>
        </div>
        <p v-if="current.description" class="px-8 pb-8 text-center text-sm text-white/85">
          {{ current.description }}
        </p>
      </div>
    </Transition>
  </Teleport>
</template>
