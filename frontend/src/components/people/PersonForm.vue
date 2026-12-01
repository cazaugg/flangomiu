<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseBadge from '@/components/ui/BaseBadge.vue'
import BaseField from '@/components/ui/BaseField.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import BaseTextarea from '@/components/ui/BaseTextarea.vue'
import type { PersonSubmitPayload } from '@/api'
import { toDateInput } from '@/lib/date'
import { useAuthStore } from '@/stores/auth'
import type { Person, UserRole } from '@/types'

const props = withDefaults(
  defineProps<{
    open: boolean
    initial?: Person | null
    title: string
    submitLabel?: string
    showAccount?: boolean
  }>(),
  { initial: null, showAccount: false },
)
const emit = defineEmits<{
  close: []
  submit: [PersonSubmitPayload]
  resetPassword: [string]
  deactivate: []
}>()

const { t } = useI18n()
const auth = useAuthStore()

const form = reactive({
  name: '',
  description: '',
  birthday: '',
  username: '',
  password: '',
  role: 'read',
})
const newPassword = ref('')

const editing = computed(() => !!props.initial)
const hasAccount = computed(() => !!props.initial?.account)
const isSelf = computed(() => auth.user !== null && auth.user.id === props.initial?.id)

const roleOptions = computed(() => [
  { value: 'admin', label: t('people.roles.admin') },
  { value: 'write', label: t('people.roles.write') },
  { value: 'read', label: t('people.roles.read') },
])

const roleTones: Record<UserRole, 'brand' | 'success' | 'neutral'> = {
  admin: 'brand',
  write: 'success',
  read: 'neutral',
}

const statusHint = computed(() => {
  if (hasAccount.value) return t('people.accountActive')
  return editing.value ? t('people.noAccountHint') : t('people.accountOptional')
})

// Account fields block the save when only partially filled in, so a
// typed login is never silently dropped.
const saveDisabled = computed(
  () =>
    !form.name.trim() ||
    (props.showAccount &&
      !hasAccount.value &&
      !!form.username.trim() &&
      form.password.length < 8),
)

watch(
  () => [props.open, props.initial],
  () => {
    form.name = props.initial?.name ?? ''
    form.description = props.initial?.description ?? ''
    form.birthday = toDateInput(props.initial?.birthday)
    form.username = props.initial?.account?.username ?? ''
    form.password = ''
    form.role = props.initial?.account?.role ?? 'read'
    newPassword.value = ''
  },
  { immediate: true },
)

function submit() {
  if (!form.name.trim() || saveDisabled.value) return
  const payload: PersonSubmitPayload = {
    name: form.name.trim(),
    description: form.description,
    birthday: form.birthday || null,
  }
  if (props.showAccount) {
    if (hasAccount.value) {
      payload.account = { username: form.username.trim(), role: form.role as UserRole }
    } else if (form.username.trim()) {
      payload.account = {
        username: form.username.trim(),
        password: form.password,
        role: form.role as UserRole,
      }
    }
  }
  emit('submit', payload)
}

function resetPassword() {
  if (newPassword.value.length < 8) return
  emit('resetPassword', newPassword.value)
  newPassword.value = ''
}

function deactivate() {
  if (!hasAccount.value) return
  if (confirm(t('people.deactivateAccountConfirm'))) emit('deactivate')
}
</script>

<template>
  <BaseModal :open="open" :title="title" @close="emit('close')">
    <form class="space-y-4" @submit.prevent="submit">
      <BaseField label="Name">
        <BaseInput v-model="form.name" placeholder="z. B. Oma Rosa" />
      </BaseField>
      <BaseField label="Geburtstag" hint="Wird im Kalender als wiederkehrender Eintrag angezeigt.">
        <BaseInput v-model="form.birthday" type="date" />
      </BaseField>
      <BaseField label="Beschreibung">
        <BaseTextarea v-model="form.description" placeholder="optional" />
      </BaseField>

      <div
        v-if="showAccount"
        class="overflow-hidden rounded-2xl border border-sand-200 bg-white/80"
      >
        <div class="flex items-center gap-3 border-b border-sand-200/70 px-4 py-3">
          <span class="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-flamingo-100 text-base">
            🔑
          </span>
          <div class="min-w-0 flex-1">
            <p class="text-sm font-medium text-clay-700">{{ t('people.account') }}</p>
            <p class="truncate text-xs text-stone-400">{{ statusHint }}</p>
          </div>
          <BaseBadge v-if="hasAccount" :tone="roleTones[form.role as UserRole]">
            {{ t(`people.roles.${form.role}`) }}
          </BaseBadge>
        </div>

        <div class="grid gap-3 px-4 py-4 sm:grid-cols-2">
          <BaseField :label="t('auth.username')">
            <BaseInput v-model="form.username" name="username" autocomplete="off" />
          </BaseField>
          <BaseField v-if="!hasAccount" :label="t('auth.password')" :hint="t('people.passwordHint')">
            <BaseInput v-model="form.password" type="password" autocomplete="new-password" />
          </BaseField>
          <BaseField :label="t('people.role')" :hint="isSelf ? t('people.selfRoleHint') : undefined">
            <BaseSelect v-model="form.role" :options="roleOptions" :disabled="hasAccount && isSelf" />
          </BaseField>
        </div>

        <template v-if="hasAccount">
          <div class="space-y-1.5 border-t border-sand-200/70 px-4 py-3">
            <span class="block text-sm font-medium text-stone-700">
              {{ t('people.resetPassword') }}
            </span>
            <div class="flex items-center gap-2">
              <div class="min-w-0 flex-1">
                <BaseInput
                  v-model="newPassword"
                  type="password"
                  autocomplete="new-password"
                  :placeholder="t('auth.newPassword')"
                />
              </div>
              <BaseButton
                size="sm"
                variant="secondary"
                class="shrink-0 whitespace-nowrap"
                :disabled="newPassword.length < 8"
                @click="resetPassword"
              >
                {{ t('people.setPassword') }}
              </BaseButton>
            </div>
          </div>

          <div
            class="flex flex-wrap items-center justify-between gap-2 border-t border-sand-200/70 bg-sand-50/70 px-4 py-2.5"
          >
            <p class="text-xs text-stone-400">{{ t('people.deactivateHint') }}</p>
            <BaseButton
              size="sm"
              variant="ghost"
              class="shrink-0 !text-brick-600 hover:!text-brick-600 hover:!bg-flamingo-100"
              @click="deactivate"
            >
              {{ t('people.deactivateAccount') }}
            </BaseButton>
          </div>
        </template>
      </div>

      <div class="flex justify-end gap-2 pt-2">
        <BaseButton variant="ghost" @click="emit('close')">{{ t('common.cancel') }}</BaseButton>
        <BaseButton type="submit" :disabled="saveDisabled">
          {{ submitLabel ?? t('common.save') }}
        </BaseButton>
      </div>
    </form>
  </BaseModal>
</template>
