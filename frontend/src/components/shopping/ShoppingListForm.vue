<script setup lang="ts">
import { reactive, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseField from '@/components/ui/BaseField.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import type { ShoppingListPayload } from '@/api'

const props = defineProps<{
  open: boolean
  title: string
}>()

const emit = defineEmits<{ close: []; submit: [ShoppingListPayload] }>()
const { t } = useI18n()

const form = reactive({ name: '' })

watch(
  () => props.open,
  (open) => {
    if (open) form.name = ''
  },
  { immediate: true },
)

function submit() {
  const name = form.name.trim()
  if (!name) return
  emit('submit', { name })
}
</script>

<template>
  <BaseModal :open="open" :title="title" @close="emit('close')">
    <form class="space-y-4" @submit.prevent="submit">
      <BaseField :label="t('shopping.listName')">
        <BaseInput
          v-model="form.name"
          maxlength="120"
          :placeholder="t('shopping.listNamePlaceholder')"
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
