<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import BaseSpinner from '@/components/ui/BaseSpinner.vue'
import { immichApi } from '@/api'
import type { ImmichAsset } from '@/types'

const props = withDefaults(defineProps<{ open: boolean; single?: boolean; title?: string }>(), {
  single: false,
  title: '',
})
const emit = defineEmits<{ close: []; select: [string[]] }>()

const { t } = useI18n()

const query = ref('')
const appliedQuery = ref('')
const items = ref<ImmichAsset[]>([])
const page = ref(1)
const hasMore = ref(false)
const loading = ref(false)
const loadingMore = ref(false)
const error = ref('')
const selected = ref<string[]>([])
const failed = ref<Record<string, boolean>>({})
const year = ref('')
const month = ref('')
const appliedFrom = ref('')
const appliedTo = ref('')
const scrollContainer = ref<HTMLElement | null>(null)
const sentinel = ref<HTMLElement | null>(null)
let observer: IntersectionObserver | null = null
let requestSeq = 0

const currentYear = new Date().getFullYear()
const yearOptions = computed(() => [
  { value: '', label: t('immich.allYears') },
  ...Array.from({ length: currentYear - 1950 + 1 }, (_, index) => {
    const value = String(currentYear - index)
    return { value, label: value }
  }),
])
const monthKeys = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec']
const monthOptions = computed(() => [
  { value: '', label: t('immich.allMonths') },
  ...monthKeys.map((key, index) => ({
    value: String(index + 1),
    label: t(`immich.months.${key}`),
  })),
])

function pad2(value: number): string {
  return String(value).padStart(2, '0')
}

function selectedRange(): { from: string; to: string } {
  if (!year.value) return { from: '', to: '' }
  const y = Number(year.value)
  if (month.value) {
    const m = Number(month.value)
    const lastDay = new Date(y, m, 0).getDate()
    return {
      from: `${y}-${pad2(m)}-01`,
      to: `${y}-${pad2(m)}-${pad2(lastDay)}`,
    }
  }
  return { from: `${y}-01-01`, to: `${y}-12-31` }
}

function applyDateFilter() {
  const { from, to } = selectedRange()
  if (from === appliedFrom.value && to === appliedTo.value) return
  appliedFrom.value = from
  appliedTo.value = to
  fetchPage(1, true)
}

function setYear(value: string | undefined) {
  year.value = value ?? ''
  if (!year.value) month.value = ''
  applyDateFilter()
}

function setMonth(value: string | undefined) {
  if (!year.value) return
  month.value = value ?? ''
  applyDateFilter()
}

async function fetchPage(nextPage: number, reset: boolean) {
  const requestToken = ++requestSeq
  if (reset) {
    loading.value = true
    loadingMore.value = false
    error.value = ''
    items.value = []
  } else {
    loadingMore.value = true
    error.value = ''
  }
  try {
    const result = await immichApi.assets({
      q: appliedQuery.value,
      page: nextPage,
      from: appliedFrom.value || undefined,
      to: appliedTo.value || undefined,
    })
    if (requestToken !== requestSeq) return
    items.value = reset ? result.items : [...items.value, ...result.items]
    page.value = nextPage
    hasMore.value = result.hasMore
  } catch (err) {
    if (requestToken === requestSeq) error.value = (err as Error).message
  } finally {
    if (requestToken === requestSeq) {
      loading.value = false
      loadingMore.value = false
    }
  }
}

function search() {
  appliedQuery.value = query.value.trim()
  fetchPage(1, true)
}

function loadMore() {
  if (loading.value || loadingMore.value || !hasMore.value) return
  fetchPage(page.value + 1, false)
}

function disconnectObserver() {
  observer?.disconnect()
  observer = null
}

function connectObserver() {
  disconnectObserver()
  const root = scrollContainer.value
  const target = sentinel.value
  if (!props.open || !root || !target || typeof IntersectionObserver === 'undefined') return
  observer = new IntersectionObserver(
    (entries) => {
      if (entries.some((entry) => entry.isIntersecting) && !error.value) loadMore()
    },
    { root, rootMargin: '200px 0px' },
  )
  observer.observe(target)
}

watch([() => props.open, sentinel], connectObserver, { flush: 'post' })
onBeforeUnmount(disconnectObserver)

function reset() {
  requestSeq += 1
  query.value = ''
  appliedQuery.value = ''
  year.value = ''
  month.value = ''
  appliedFrom.value = ''
  appliedTo.value = ''
  items.value = []
  page.value = 1
  hasMore.value = false
  error.value = ''
  selected.value = []
  failed.value = {}
  loading.value = false
  loadingMore.value = false
}

watch(
  () => props.open,
  (open) => {
    if (open) {
      reset()
      fetchPage(1, true)
    }
  },
  { immediate: true },
)

function toggle(asset: ImmichAsset) {
  if (props.single) {
    selected.value = selected.value.includes(asset.id) ? [] : [asset.id]
    return
  }
  selected.value = selected.value.includes(asset.id)
    ? selected.value.filter((id) => id !== asset.id)
    : [...selected.value, asset.id]
}

function confirm() {
  if (!selected.value.length) return
  emit('select', [...selected.value])
}

function markFailed(assetId: string) {
  failed.value = { ...failed.value, [assetId]: true }
}
</script>

<template>
  <BaseModal :open="open" :title="title || t('immich.title')" @close="emit('close')">
    <div class="space-y-4">
      <form class="flex gap-2" @submit.prevent="search">
        <BaseInput
          v-model="query"
          type="search"
          :placeholder="t('immich.searchPlaceholder')"
        />
        <BaseButton type="submit" variant="secondary" :disabled="loading">
          {{ t('immich.search') }}
        </BaseButton>
      </form>

      <div class="grid grid-cols-2 gap-2">
        <label class="block space-y-1">
          <span class="text-xs text-stone-500">{{ t('immich.year') }}</span>
          <BaseSelect
            :model-value="year"
            :options="yearOptions"
            @update:model-value="setYear"
          />
        </label>
        <label class="block space-y-1">
          <span class="text-xs text-stone-500">{{ t('immich.month') }}</span>
          <BaseSelect
            :model-value="month"
            :options="monthOptions"
            :disabled="!year"
            @update:model-value="setMonth"
          />
        </label>
      </div>

      <div v-if="loading" class="flex justify-center py-10">
        <BaseSpinner />
      </div>

      <p v-else-if="error && !items.length" class="rounded-2xl bg-white/70 p-4 text-sm text-clay-700">
        {{ error }}
      </p>

      <p v-else-if="!items.length" class="rounded-2xl bg-white/70 p-4 text-sm text-stone-500">
        {{ t('immich.empty') }}
      </p>

      <div v-else ref="scrollContainer" class="max-h-[55vh] overflow-y-auto">
        <div class="grid grid-cols-3 gap-2 sm:grid-cols-4">
          <button
            v-for="asset in items"
            :key="asset.id"
            type="button"
            class="group relative aspect-square overflow-hidden rounded-xl border-2 bg-sand-100 transition"
            :class="
              selected.includes(asset.id)
                ? 'border-flamingo-500'
                : 'border-transparent hover:border-flamingo-300'
            "
            :title="asset.name"
            @click="toggle(asset)"
          >
            <img
              v-if="!failed[asset.id]"
              :src="immichApi.thumbUrl(asset.id)"
              :alt="asset.name"
              class="h-full w-full object-cover"
              loading="lazy"
              @error="markFailed(asset.id)"
            />
            <span v-else class="grid h-full w-full place-items-center text-lg text-stone-400">
              🖼️
            </span>
            <span
              v-if="selected.includes(asset.id)"
              class="absolute right-1 top-1 grid h-6 w-6 place-items-center rounded-full bg-flamingo-500 text-xs font-semibold text-white shadow"
            >
              {{ selected.indexOf(asset.id) + 1 }}
            </span>
          </button>
        </div>
        <div v-if="hasMore" ref="sentinel" class="h-1" aria-hidden="true" />
      </div>

      <p v-if="error && items.length" class="rounded-2xl bg-white/70 p-4 text-sm text-clay-700">
        {{ error }}
      </p>

      <div v-if="hasMore && !loading" class="flex justify-center">
        <BaseButton variant="ghost" size="sm" :disabled="loadingMore" @click="loadMore">
          {{ loadingMore ? '…' : t('immich.loadMore') }}
        </BaseButton>
      </div>

      <div class="flex flex-wrap items-center justify-between gap-2 border-t border-sand-200 pt-4">
        <span class="text-sm text-stone-500">
          {{ t('immich.selected', { count: selected.length }) }}
        </span>
        <div class="flex gap-2">
          <BaseButton variant="ghost" @click="emit('close')">
            {{ t('common.cancel') }}
          </BaseButton>
          <BaseButton :disabled="!selected.length" @click="confirm">
            {{ t('immich.apply') }}
          </BaseButton>
        </div>
      </div>
    </div>
  </BaseModal>
</template>
