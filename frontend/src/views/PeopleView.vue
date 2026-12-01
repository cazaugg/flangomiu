<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import PersonCard from '@/components/people/PersonCard.vue'
import PersonForm from '@/components/people/PersonForm.vue'
import BaseButton from '@/components/ui/BaseButton.vue'
import BaseEmptyState from '@/components/ui/BaseEmptyState.vue'
import BasePageHeader from '@/components/ui/BasePageHeader.vue'
import BaseSpinner from '@/components/ui/BaseSpinner.vue'
import type { PersonSubmitPayload } from '@/api'
import { useAuthStore } from '@/stores/auth'
import { usePeopleStore } from '@/stores/people'
import { useUiStore } from '@/stores/ui'
import type { Person } from '@/types'

const { t } = useI18n()
const auth = useAuthStore()
const people = usePeopleStore()
const ui = useUiStore()

const formOpen = ref(false)
const editing = ref<Person | null>(null)

onMounted(() => people.fetchAll())

function openCreate() {
  editing.value = null
  formOpen.value = true
}

function openEdit(person: Person) {
  editing.value = person
  formOpen.value = true
}

function syncFromStore() {
  if (editing.value) {
    editing.value = people.items.find((item) => item.id === editing.value!.id) ?? editing.value
  }
}

async function submit(payload: PersonSubmitPayload) {
  const { account, ...personFields } = payload
  try {
    if (editing.value) {
      const id = editing.value.id
      await people.update(id, personFields)
      if (account) {
        if (editing.value.account) {
          await people.updateAccount(id, { username: account.username, role: account.role })
          ui.success(t('people.accountUpdated'))
        } else {
          await people.createAccount(id, account)
          ui.success(t('people.accountCreated'))
        }
      } else {
        ui.success('Person aktualisiert.')
      }
      syncFromStore()
      formOpen.value = false
    } else {
      const created = await people.create(personFields)
      if (account) {
        try {
          await people.createAccount(created.id, account)
          ui.success(t('people.personAccountCreated'))
        } catch (error) {
          // The person is saved already: keep the modal open as that
          // person's editor so the login can be fixed without creating
          // a duplicate person.
          editing.value = created
          ui.error((error as Error).message)
          return
        }
      } else {
        ui.success('Person hinzugefügt.')
      }
      formOpen.value = false
    }
  } catch (error) {
    ui.error((error as Error).message)
  }
}

async function remove(person: Person) {
  if (!confirm(t('common.confirmDelete'))) return
  try {
    await people.remove(person.id)
    ui.success('Gelöscht.')
  } catch (error) {
    ui.error((error as Error).message)
  }
}

async function resetAccountPassword(password: string) {
  if (!editing.value) return
  try {
    await people.resetAccountPassword(editing.value.id, password)
    ui.success(t('people.passwordReset'))
  } catch (error) {
    ui.error((error as Error).message)
  }
}

async function deactivateAccount() {
  if (!editing.value) return
  try {
    await people.removeAccount(editing.value.id)
    syncFromStore()
    ui.success(t('people.accountDeactivated'))
    formOpen.value = false
  } catch (error) {
    ui.error((error as Error).message)
  }
}
</script>

<template>
  <div class="space-y-6">
    <BasePageHeader :title="t('people.title')" :subtitle="t('people.subtitle')">
      <BaseButton v-if="auth.isWriter" @click="openCreate">＋ {{ t('people.new') }}</BaseButton>
    </BasePageHeader>

    <div v-if="people.loading" class="flex justify-center py-12"><BaseSpinner /></div>

    <div v-else-if="people.sorted.length" class="grid gap-3 sm:grid-cols-2">
      <PersonCard
        v-for="person in people.sorted"
        :key="person.id"
        :person="person"
        :show-actions="auth.isWriter"
        @edit="openEdit"
        @remove="remove"
      />
    </div>

    <BaseEmptyState v-else :title="t('people.empty')" :message="t('people.emptyHint')">
      <BaseButton v-if="auth.isWriter" @click="openCreate">＋ {{ t('people.new') }}</BaseButton>
    </BaseEmptyState>

    <PersonForm
      :open="formOpen"
      :initial="editing"
      :title="editing ? t('people.edit') : t('people.new')"
      :show-account="auth.isAdmin"
      @close="formOpen = false"
      @submit="submit"
      @reset-password="resetAccountPassword"
      @deactivate="deactivateAccount"
    />
  </div>
</template>
