<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseField from '@/components/ui/BaseField.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import BaseTextarea from '@/components/ui/BaseTextarea.vue'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'
import type { ShoppingItemPayload } from '@/api'
import type { ShoppingItem, ShoppingList, ShoppingTemplate } from '@/types'

const props = defineProps<{
  open: boolean
  lists: ShoppingList[]
  templates: ShoppingTemplate[]
  initial?: ShoppingItem | null
  listId?: number | null
  title: string
}>()

const emit = defineEmits<{ close: []; submit: [ShoppingItemPayload] }>()
const { t } = useI18n()

const form = reactive({
  list_id: 0,
  name: '',
  quantity: '',
  note: '',
  is_regular: false,
})

const selectedTemplate = ref('')

const regularOptions = [
  { value: 'yes', label: 'Ja' },
  { value: 'no', label: 'Nein' },
]

const listOptions = computed(() =>
  props.lists.map((list) => ({ value: String(list.id), label: list.name })),
)

const templateOptions = computed(() => {
  const available = props.templates.filter(
    (template) => template.list_id === form.list_id,
  )
  if (!available.length) return []
  return [
    { value: '', label: t('shopping.templatePlaceholder') },
    ...available.map((template) => ({
      value: String(template.id),
      label: template.name,
    })),
  ]
})

const listModel = computed({
  get: () => String(form.list_id || ''),
  set: (value: string) => {
    form.list_id = Number(value) || 0
  },
})

const regularModel = computed({
  get: () => (form.is_regular ? 'yes' : 'no'),
  set: (value: string) => {
    form.is_regular = value === 'yes'
  },
})

watch(
  () => [props.open, props.initial, props.listId],
  () => {
    selectedTemplate.value = ''
    form.list_id = props.initial?.list_id ?? props.listId ?? props.lists[0]?.id ?? 0
    form.name = props.initial?.name ?? ''
    form.quantity = props.initial?.quantity ?? ''
    form.note = props.initial?.note ?? ''
    form.is_regular = props.initial?.is_regular ?? false
  },
  { immediate: true },
)

watch(selectedTemplate, (value) => {
  if (!value) return
  const template = props.templates.find((entry) => String(entry.id) === value)
  if (template) {
    form.name = template.name
    // A Stammartikel is by definition a regular purchase.
    form.is_regular = true
  }
})

watch(
  () => form.list_id,
  () => {
    selectedTemplate.value = ''
  },
)

function submit() {
  const name = form.name.trim()
  if (!name || !form.list_id) return
  emit('submit', {
    list_id: form.list_id,
    name,
    quantity: form.quantity.trim(),
    note: form.note,
    is_regular: form.is_regular,
  })
}
</script>

<template>
  <BaseModal :open="open" :title="title" @close="emit('close')">
    <form class="space-y-4" @submit.prevent="submit">
      <BaseField :label="t('shopping.list')">
        <BaseSelect v-model="listModel" :options="listOptions" />
      </BaseField>

      <BaseField
        v-if="templateOptions.length"
        :label="t('shopping.template')"
        :hint="t('shopping.templateHint')"
      >
        <BaseSelect v-model="selectedTemplate" :options="templateOptions" />
      </BaseField>

      <BaseField :label="t('shopping.name')">
        <BaseInput
          v-model="form.name"
          maxlength="255"
          :placeholder="t('shopping.namePlaceholder')"
        />
      </BaseField>

      <div class="grid gap-3 sm:grid-cols-2">
        <BaseField :label="t('shopping.quantity')">
          <BaseInput
            v-model="form.quantity"
            maxlength="80"
            :placeholder="t('shopping.quantityPlaceholder')"
          />
        </BaseField>
        <BaseField :label="t('shopping.regular')" :hint="t('shopping.regularHint')">
          <SegmentedControl v-model="regularModel" :options="regularOptions" />
        </BaseField>
      </div>

      <BaseField :label="t('shopping.note')">
        <BaseTextarea
          v-model="form.note"
          :rows="2"
          :placeholder="t('shopping.notePlaceholder')"
        />
      </BaseField>

      <div class="flex justify-end gap-2 pt-2">
        <BaseButton variant="ghost" @click="emit('close')">
          {{ t('common.cancel') }}
        </BaseButton>
        <BaseButton type="submit" :disabled="!form.name.trim()">
          {{ t('common.save') }}
        </BaseButton>
      </div>
    </form>
  </BaseModal>
</template>
