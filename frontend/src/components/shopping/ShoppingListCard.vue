<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import ShoppingItemRow from './ShoppingItemRow.vue'
import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCard from '@/components/ui/BaseCard.vue'
import type { ShoppingItem, ShoppingList, ShoppingTemplate } from '@/types'

const props = defineProps<{
  list: ShoppingList
  openItems: ShoppingItem[]
  doneItems: ShoppingItem[]
  templates: ShoppingTemplate[]
  canWrite: boolean
}>()

const emit = defineEmits<{
  add: []
  edit: [ShoppingItem]
  remove: [ShoppingItem]
  toggle: [ShoppingItem]
  reorder: [number[]]
  manageTemplates: []
}>()

const { t } = useI18n()
const showDone = ref(false)
const openListRef = ref<HTMLElement | null>(null)
const dragIndex = ref<number | null>(null)
const dropIndex = ref<number | null>(null)
const dropLineY = ref<number | null>(null)
const pointerId = ref<number | null>(null)

function updateDropIndex(event: PointerEvent) {
  const container = openListRef.value
  if (!container) return
  const rows = Array.from(
    container.querySelectorAll<HTMLElement>('[data-reorderable]'),
  )
  if (!rows.length) {
    dropIndex.value = 0
    dropLineY.value = null
    return
  }

  let target = rows.length
  for (let index = 0; index < rows.length; index += 1) {
    const rect = rows[index].getBoundingClientRect()
    if (event.clientY < rect.top + rect.height / 2) {
      target = index
      break
    }
  }
  dropIndex.value = target

  const containerRect = container.getBoundingClientRect()
  if (target < rows.length) {
    dropLineY.value =
      rows[target].getBoundingClientRect().top - containerRect.top - 4
  } else {
    dropLineY.value =
      rows[rows.length - 1].getBoundingClientRect().bottom -
      containerRect.top +
      2
  }
}

function stopDrag() {
  window.removeEventListener('pointermove', onPointerMove)
  window.removeEventListener('pointerup', onPointerUp)
  window.removeEventListener('pointercancel', onPointerCancel)
  document.body.classList.remove('select-none')
  dragIndex.value = null
  dropIndex.value = null
  dropLineY.value = null
  pointerId.value = null
}

function startDrag(index: number, event: PointerEvent) {
  if (!props.canWrite || dragIndex.value !== null) return
  dragIndex.value = index
  pointerId.value = event.pointerId
  document.body.classList.add('select-none')
  window.addEventListener('pointermove', onPointerMove)
  window.addEventListener('pointerup', onPointerUp)
  window.addEventListener('pointercancel', onPointerCancel)
  updateDropIndex(event)
}

function onPointerMove(event: PointerEvent) {
  if (event.pointerId !== pointerId.value) return
  updateDropIndex(event)
}

function onPointerUp(event: PointerEvent) {
  if (event.pointerId !== pointerId.value) return
  updateDropIndex(event)

  const source = dragIndex.value
  const insertion = dropIndex.value
  if (source !== null && insertion !== null) {
    const target = insertion > source ? insertion - 1 : insertion
    if (target !== source) {
      const order = [...props.openItems]
      const [moved] = order.splice(source, 1)
      order.splice(target, 0, moved)
      emit('reorder', order.map((item) => item.id))
    }
  }
  stopDrag()
}

function onPointerCancel(event: PointerEvent) {
  if (event.pointerId !== pointerId.value) return
  stopDrag()
}

onBeforeUnmount(stopDrag)
</script>

<template>
  <BaseCard class="flex flex-col gap-3">
    <div class="flex flex-wrap items-start justify-between gap-2">
      <div class="min-w-0">
        <h2 class="truncate font-display text-xl font-semibold text-clay-700">
          {{ list.name }}
        </h2>
        <p class="text-xs text-stone-400">
          {{ t('shopping.openCount', { count: openItems.length }) }} ·
          {{ t('shopping.doneCount', { count: doneItems.length }) }}
        </p>
      </div>
      <BaseButton v-if="canWrite" size="sm" @click="emit('add')">
        ＋ {{ t('shopping.addShort') }}
      </BaseButton>
    </div>

    <div v-if="openItems.length" ref="openListRef" class="relative space-y-2">
      <div
        v-if="dragIndex !== null && dropLineY !== null"
        class="pointer-events-none absolute inset-x-0 z-10 h-0.5 -translate-y-1/2 rounded-full bg-flamingo-400 shadow-sm"
        :style="{ top: `${dropLineY}px` }"
      />
      <ShoppingItemRow
        v-for="(item, index) in openItems"
        :key="item.id"
        :item="item"
        :can-write="canWrite"
        data-reorderable
        :class="{ 'opacity-40': dragIndex === index }"
        @toggle="emit('toggle', item)"
        @edit="emit('edit', item)"
        @remove="emit('remove', item)"
        @dragstart="startDrag(index, $event)"
      />
    </div>

    <p
      v-else
      class="rounded-2xl border border-dashed border-sand-300 bg-white/40 px-3 py-6 text-center text-sm text-stone-400"
    >
      {{ t('shopping.empty') }}
    </p>

    <div v-if="doneItems.length" class="border-t border-sand-200 pt-2">
      <button
        type="button"
        class="flex w-full items-center justify-between rounded-xl px-2 py-1.5 text-left text-xs font-medium text-stone-400 transition hover:bg-sand-50 hover:text-clay-700"
        :aria-expanded="showDone"
        @click="showDone = !showDone"
      >
        <span>
          {{
            showDone
              ? t('shopping.hideDone')
              : t('shopping.showDone', { count: doneItems.length })
          }}
        </span>
        <span>{{ showDone ? '▴' : '▾' }}</span>
      </button>
      <div v-if="showDone" class="mt-2 space-y-2">
        <ShoppingItemRow
          v-for="item in doneItems"
          :key="item.id"
          :item="item"
          :can-write="canWrite"
          @toggle="emit('toggle', item)"
          @edit="emit('edit', item)"
          @remove="emit('remove', item)"
        />
      </div>
    </div>

    <div v-if="canWrite" class="pt-1">
      <button
        type="button"
        class="inline-flex items-center gap-1.5 rounded-full bg-sand-100 px-3 py-1.5 text-xs font-medium text-stone-500 transition hover:bg-sand-200 hover:text-clay-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-flamingo-400/50"
        @click="emit('manageTemplates')"
      >
        ★ {{ t('shopping.manageTemplates') }}
        <span class="rounded-full bg-white px-1.5 py-0.5 text-[10px] text-stone-400">
          {{ templates.length }}
        </span>
      </button>
    </div>
  </BaseCard>
</template>
