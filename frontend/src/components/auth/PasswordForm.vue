<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseField from '@/components/ui/BaseField.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

const props = defineProps<{ open: boolean }>()
const emit = defineEmits<{ close: [] }>()

const { t } = useI18n()
const auth = useAuthStore()
const ui = useUiStore()

const form = reactive({ current: '', next: '' })
const error = ref('')
const busy = ref(false)

watch(
  () => props.open,
  (open) => {
    if (open) {
      form.current = ''
      form.next = ''
      error.value = ''
    }
  },
)

async function submit() {
  error.value = ''
  busy.value = true
  try {
    await auth.changePassword(form.current, form.next)
    ui.success(t('auth.passwordChanged'))
    emit('close')
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <BaseModal :open="open" :title="t('auth.changePassword')" @close="emit('close')">
    <form class="space-y-4" @submit.prevent="submit">
      <BaseField :label="t('auth.currentPassword')">
        <BaseInput v-model="form.current" type="password" autocomplete="current-password" />
      </BaseField>
      <BaseField :label="t('auth.newPassword')" :hint="t('auth.passwordLength')">
        <BaseInput v-model="form.next" type="password" autocomplete="new-password" />
      </BaseField>
      <p v-if="error" class="text-sm text-flamingo-700">{{ error }}</p>
      <div class="flex justify-end gap-2 pt-2">
        <BaseButton variant="ghost" @click="emit('close')">{{ t('common.cancel') }}</BaseButton>
        <BaseButton type="submit" :disabled="busy || !form.current || form.next.length < 8">
          {{ t('common.save') }}
        </BaseButton>
      </div>
    </form>
  </BaseModal>
</template>
