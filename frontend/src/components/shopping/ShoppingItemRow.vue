<script setup lang="ts">
import { useI18n } from 'vue-i18n'

import BaseBadge from '@/components/ui/BaseBadge.vue'
import type { ShoppingItem } from '@/types'

withDefaults(
  defineProps<{
    item: ShoppingItem
    canWrite?: boolean
  }>(),
  { canWrite: false },
)

const emit = defineEmits<{
  toggle: []
  edit: []
  remove: []
  dragstart: [PointerEvent]
}>()

const { t } = useI18n()
</script>

<template>
  <article
    class="surface-card flex items-center gap-2.5 rounded-2xl px-3 py-3 transition hover:-translate-y-0.5"
    :class="{ 'opacity-60': item.is_done }"
  >
    <span
      v-if="canWrite && !item.is_done"
      class="flex h-9 w-6 shrink-0 touch-none cursor-grab select-none items-center justify-center text-xs text-stone-300 transition hover:text-stone-500 active:cursor-grabbing sm:w-4"
      :title="t('shopping.drag')"
      aria-hidden="true"
      @pointerdown.stop.prevent="emit('dragstart', $event)"
    >
      ⠿
    </span>

    <div class="min-w-0 flex-1">
      <div class="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
        <p
          class="break-words text-sm font-medium"
          :class="item.is_done ? 'text-stone-400 line-through' : 'text-stone-900'"
        >
          {{ item.name }}
        </p>
        <span v-if="item.quantity" class="shrink-0 text-xs text-stone-400">
          {{ item.quantity }}
        </span>
        <BaseBadge v-if="item.is_regular" tone="brand" class="!px-2 !py-0.5 text-[10px]">
          ★ {{ t('shopping.regularBadge') }}
        </BaseBadge>
      </div>
      <p
        v-if="item.note"
        class="mt-0.5 whitespace-pre-line break-words text-xs leading-relaxed text-stone-400"
      >
        {{ item.note }}
      </p>
    </div>

    <div v-if="canWrite" class="flex shrink-0 items-center gap-0.5">
      <button
        type="button"
        class="inline-flex h-9 w-9 items-center justify-center rounded-full text-base transition focus:outline-none focus-visible:ring-2 focus-visible:ring-flamingo-400/50"
        :class="
          item.is_done
            ? 'bg-emerald-100 text-emerald-700 hover:bg-emerald-200'
            : 'text-stone-500 hover:bg-emerald-50 hover:text-emerald-700'
        "
        :aria-label="item.is_done ? t('shopping.restore') : t('shopping.done')"
        :title="item.is_done ? t('shopping.restore') : t('shopping.done')"
        @click="emit('toggle')"
      >
        ✓
      </button>
      <button
        type="button"
        class="inline-flex h-9 w-9 items-center justify-center rounded-full text-base text-stone-500 transition hover:bg-sand-100 hover:text-clay-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-flamingo-400/50"
        :aria-label="t('shopping.editItem')"
        :title="t('shopping.editItem')"
        @click="emit('edit')"
      >
        ✎
      </button>
      <button
        type="button"
        class="inline-flex h-9 w-9 items-center justify-center rounded-full text-base text-stone-500 transition hover:bg-red-50 hover:text-red-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-flamingo-400/50"
        :aria-label="t('shopping.itemDelete')"
        :title="t('shopping.itemDelete')"
        @click="emit('remove')"
      >
        🗑
      </button>
    </div>
  </article>
</template>
