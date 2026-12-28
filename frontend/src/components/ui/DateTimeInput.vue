<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  addDays,
  addMonths,
  endOfMonth,
  endOfWeek,
  format,
  isSameDay,
  isSameMonth,
  startOfMonth,
  startOfWeek,
  subMonths,
} from 'date-fns'
import { de } from 'date-fns/locale'

import { toDate } from '@/lib/date'
import BaseIconButton from './BaseIconButton.vue'

const props = defineProps<{ modelValue: string; disabled?: boolean; dateOnly?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [string] }>()

const WEEKDAYS = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So']
const HOURS = Array.from({ length: 24 }, (_, index) => index)
const MINUTES = Array.from({ length: 60 }, (_, index) => index)

const root = ref<HTMLElement | null>(null)
const trigger = ref<HTMLElement | null>(null)
const panel = ref<HTMLElement | null>(null)
const panelStyle = ref<Record<string, string>>({})
const open = ref(false)

const PANEL_WIDTH = 288
const PANEL_HEIGHT = 360

const initial = toDate(props.modelValue)
const now = new Date()
const selected = ref<Date | null>(initial)
const hour = ref(initial?.getHours() ?? now.getHours())
const minute = ref(initial?.getMinutes() ?? now.getMinutes())
const viewMonth = ref(startOfMonth(initial ?? now))

const days = computed(() => {
  const gridStart = startOfWeek(startOfMonth(viewMonth.value), { weekStartsOn: 1 })
  const gridEnd = endOfWeek(endOfMonth(viewMonth.value), { weekStartsOn: 1 })
  const result: Date[] = []
  let cursor = gridStart
  while (cursor <= gridEnd) {
    result.push(cursor)
    cursor = addDays(cursor, 1)
  }
  return result
})

const display = computed(() => {
  if (!selected.value) return ''
  const datePart = format(selected.value, 'dd.MM.yyyy')
  return props.dateOnly ? datePart : `${datePart} ${pad(hour.value)}:${pad(minute.value)}`
})

function pad(value: number): string {
  return String(value).padStart(2, '0')
}

function emitValue() {
  if (!selected.value) return
  const datePart = format(selected.value, 'yyyy-MM-dd')
  emit(
    'update:modelValue',
    props.dateOnly ? `${datePart}T00:00` : `${datePart}T${pad(hour.value)}:${pad(minute.value)}`,
  )
}

function selectDay(day: Date) {
  selected.value = day
  viewMonth.value = startOfMonth(day)
  emitValue()
}

function onHourChange(event: Event) {
  hour.value = Number((event.target as HTMLSelectElement).value)
  emitValue()
}

function onMinuteChange(event: Event) {
  minute.value = Number((event.target as HTMLSelectElement).value)
  emitValue()
}

function selectNow() {
  const current = new Date()
  selected.value = current
  hour.value = current.getHours()
  minute.value = current.getMinutes()
  viewMonth.value = startOfMonth(current)
  emitValue()
}

function clear() {
  selected.value = null
  emit('update:modelValue', '')
  open.value = false
}

function updatePosition() {
  const element = trigger.value
  if (!element) return
  const rect = element.getBoundingClientRect()
  const viewportWidth = window.innerWidth
  const viewportHeight = window.innerHeight
  const width = Math.min(Math.max(rect.width, PANEL_WIDTH), viewportWidth - 16)

  let left = Math.min(rect.left, viewportWidth - width - 8)
  left = Math.max(left, 8)

  let top = rect.bottom + 8
  if (top + PANEL_HEIGHT > viewportHeight - 8 && rect.top > PANEL_HEIGHT + 8) {
    top = rect.top - PANEL_HEIGHT - 8
  }

  panelStyle.value = {
    left: `${left}px`,
    top: `${top}px`,
    width: `${width}px`,
  }
}

function toggle() {
  open.value = !open.value
  if (open.value) updatePosition()
}

function closeOnOutside(event: PointerEvent) {
  const target = event.target as Node
  if (open.value && root.value && panel.value && !root.value.contains(target) && !panel.value.contains(target)) {
    open.value = false
  }
}

function closeOnEscape(event: KeyboardEvent) {
  if (event.key === 'Escape') open.value = false
}

watch(
  () => props.modelValue,
  (value) => {
    const date = toDate(value)
    selected.value = date
    if (date) {
      hour.value = date.getHours()
      minute.value = date.getMinutes()
      viewMonth.value = startOfMonth(date)
    }
  },
)

onMounted(() => {
  document.addEventListener('pointerdown', closeOnOutside)
  document.addEventListener('keydown', closeOnEscape)
  document.addEventListener('scroll', updatePosition, true)
  window.addEventListener('resize', updatePosition)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', closeOnOutside)
  document.removeEventListener('keydown', closeOnEscape)
  document.removeEventListener('scroll', updatePosition, true)
  window.removeEventListener('resize', updatePosition)
})
</script>

<template>
  <div ref="root" class="relative">
    <button
      ref="trigger"
      type="button"
      class="flex w-full items-center justify-between gap-2 rounded-2xl border border-sand-200 bg-white px-4 py-2.5 text-left text-sm shadow-sm transition focus:border-flamingo-400 focus:outline-none focus:ring-4 focus:ring-flamingo-400/15 disabled:opacity-60"
      :class="display ? 'text-stone-900' : 'text-stone-400'"
      :disabled="disabled"
      aria-haspopup="dialog"
      :aria-expanded="open"
      @click="toggle"
    >
      <span>{{ display || (dateOnly ? 'TT.MM.JJJJ' : 'TT.MM.JJJJ HH:MM') }}</span>
      <span class="text-xs text-stone-400">▾</span>
    </button>

    <Teleport to="body">
      <div
        v-if="open"
        ref="panel"
        class="fixed z-[60] rounded-2xl border border-sand-200 bg-white p-3 shadow-2xl"
        :style="panelStyle"
        role="dialog"
      >
      <div class="mb-2 flex items-center justify-between">
        <BaseIconButton label="Vorheriger Monat" @click="viewMonth = subMonths(viewMonth, 1)">‹</BaseIconButton>
        <span class="text-sm font-medium capitalize text-clay-700">
          {{ format(viewMonth, 'MMMM yyyy', { locale: de }) }}
        </span>
        <BaseIconButton label="Nächster Monat" @click="viewMonth = addMonths(viewMonth, 1)">›</BaseIconButton>
      </div>

      <div class="grid grid-cols-7 gap-1 text-center text-[11px] font-medium text-stone-400">
        <span v-for="label in WEEKDAYS" :key="label">{{ label }}</span>
      </div>

      <div class="mt-1 grid grid-cols-7 gap-1">
        <button
          v-for="day in days"
          :key="day.toISOString()"
          type="button"
          class="grid h-8 place-items-center rounded-full text-xs transition"
          :class="[
            isSameMonth(day, viewMonth) ? 'text-stone-700' : 'text-stone-300',
            selected && isSameDay(day, selected)
              ? 'bg-flamingo-500 font-semibold text-white'
              : 'hover:bg-flamingo-100',
            !selected && isSameDay(day, new Date()) ? 'ring-1 ring-flamingo-300' : '',
          ]"
          @click="selectDay(day)"
        >
          {{ format(day, 'd') }}
        </button>
      </div>

      <div v-if="!dateOnly" class="mt-3 flex items-center gap-2 border-t border-sand-100 pt-3">
        <span class="text-xs font-medium text-stone-500">Uhrzeit</span>
        <select
          :value="hour"
          class="rounded-xl border border-sand-200 bg-white px-2 py-1.5 text-sm text-stone-900 focus:border-flamingo-400 focus:outline-none"
          @change="onHourChange"
        >
          <option v-for="value in HOURS" :key="value" :value="value">{{ pad(value) }}</option>
        </select>
        <span class="text-stone-400">:</span>
        <select
          :value="minute"
          class="rounded-xl border border-sand-200 bg-white px-2 py-1.5 text-sm text-stone-900 focus:border-flamingo-400 focus:outline-none"
          @change="onMinuteChange"
        >
          <option v-for="value in MINUTES" :key="value" :value="value">{{ pad(value) }}</option>
        </select>
        <span class="ml-auto text-[11px] text-stone-400">24 h</span>
      </div>

      <div class="mt-3 flex items-center justify-between">
        <div class="flex items-center gap-2">
          <button type="button" class="text-xs font-medium text-flamingo-600 hover:underline" @click="selectNow">
            Jetzt
          </button>
          <button
            v-if="display"
            type="button"
            class="text-xs font-medium text-stone-400 hover:text-stone-700"
            @click="clear"
          >
            Leeren
          </button>
        </div>
        <button type="button" class="text-xs font-medium text-clay-700 hover:underline" @click="open = false">
          Fertig
        </button>
      </div>
      </div>
    </Teleport>
  </div>
</template>
