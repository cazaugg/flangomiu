<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseIconButton from '@/components/ui/BaseIconButton.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import type { ShoppingList } from '@/types'

const props = defineProps<{
  open: boolean
  lists: ShoppingList[]
}>()

const emit = defineEmits<{
  close: []
  rename: [ShoppingList, string]
  remove: [ShoppingList]
  reorder: [number[]]
}>()

const { t } = useI18n()
const editingId = ref<number | null>(null)
const editingName = ref('')
const dragIndex = ref<number | null>(null)

const ordered = computed(() =>
  [...props.lists].sort(
    (a, b) => (a.position - b.position) || (a.id - b.id),
  ),
)

function startRename(list: ShoppingList) {
  editingId.value = list.id
  editingName.value = list.name
}

function cancelRename() {
  editingId.value = null
  editingName.value = ''
}

function saveRename(list: ShoppingList) {
  const name = editingName.value.trim()
  if (!name || name === list.name) {
    cancelRename()
    return
  }
  emit('rename', list, name)
  cancelRename()
}

function onDrop(index: number) {
  if (dragIndex.value === null) return
  if (dragIndex.value === index) {
    dragIndex.value = null
    return
  }
  const order = [...ordered.value]
  const [moved] = order.splice(dragIndex.value, 1)
  order.splice(index, 0, moved)
  dragIndex.value = null
  emit(
    'reorder',
    order.map((list) => list.id),
  )
}

function move(index: number, delta: number) {
  const target = index + delta
  if (target < 0 || target >= ordered.value.length) return
  const order = [...ordered.value]
  ;[order[index], order[target]] = [order[target], order[index]]
  emit(
    'reorder',
    order.map((list) => list.id),
  )
}
</script>

<template>
  <BaseModal :open="open" :title="t('shopping.manageLists')" @close="emit('close')">
    <div class="space-y-3">
      <p class="text-xs text-stone-400">{{ t('shopping.manageListsHint') }}</p>

      <div v-if="ordered.length" class="space-y-2">
        <div
          v-for="(list, index) in ordered"
          :key="list.id"
          class="surface-card flex items-center gap-2 rounded-2xl px-3 py-2.5"
          :draggable="editingId !== list.id"
          @dragstart="dragIndex = index"
          @dragend="dragIndex = null"
          @dragover.prevent
          @drop="onDrop(index)"
        >
          <span
            class="shrink-0 cursor-grab select-none text-sm text-stone-300"
            aria-hidden="true"
          >
            ⠿
          </span>

          <div class="min-w-0 flex-1">
            <template v-if="editingId === list.id">
              <BaseInput
                v-model="editingName"
                class="!py-1.5"
                maxlength="120"
                :placeholder="t('shopping.listNamePlaceholder')"
                :aria-label="t('shopping.listName')"
                @keydown.enter.prevent="saveRename(list)"
                @keydown.esc.prevent="cancelRename"
              />
            </template>
            <template v-else>
              <p class="truncate text-sm font-medium text-stone-900">{{ list.name }}</p>
              <p class="text-xs text-stone-400">
                {{ t('shopping.itemsCount', { count: list.item_count }) }} ·
                {{ t('shopping.templatesCount', { count: list.template_count }) }}
              </p>
            </template>
          </div>

          <div v-if="editingId === list.id" class="flex shrink-0 gap-1">
            <BaseButton size="sm" @click="saveRename(list)">
              {{ t('common.save') }}
            </BaseButton>
            <BaseButton size="sm" variant="ghost" @click="cancelRename">
              {{ t('common.cancel') }}
            </BaseButton>
          </div>

          <div v-else class="flex shrink-0 items-center gap-0.5">
            <button
              type="button"
              class="inline-flex h-8 w-8 items-center justify-center rounded-full text-sm text-stone-400 transition hover:bg-sand-100 hover:text-clay-700 disabled:pointer-events-none disabled:opacity-30"
              :disabled="index === 0"
              :aria-label="t('shopping.moveUp')"
              :title="t('shopping.moveUp')"
              @click="move(index, -1)"
            >
              ↑
            </button>
            <button
              type="button"
              class="inline-flex h-8 w-8 items-center justify-center rounded-full text-sm text-stone-400 transition hover:bg-sand-100 hover:text-clay-700 disabled:pointer-events-none disabled:opacity-30"
              :disabled="index === ordered.length - 1"
              :aria-label="t('shopping.moveDown')"
              :title="t('shopping.moveDown')"
              @click="move(index, 1)"
            >
              ↓
            </button>
            <BaseIconButton :label="t('shopping.editList')" @click="startRename(list)">
              ✎
            </BaseIconButton>
            <BaseIconButton :label="t('shopping.deleteList')" @click="emit('remove', list)">
              🗑
            </BaseIconButton>
          </div>
        </div>
      </div>

      <p v-else class="rounded-2xl border border-dashed border-sand-300 px-4 py-8 text-center text-sm text-stone-400">
        {{ t('shopping.noLists') }}
      </p>

      <div class="flex justify-end pt-2">
        <BaseButton variant="ghost" @click="emit('close')">
          {{ t('common.close') }}
        </BaseButton>
      </div>
    </div>
  </BaseModal>
</template>
