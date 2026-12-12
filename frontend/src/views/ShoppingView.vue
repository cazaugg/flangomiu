<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import ShoppingForm from '@/components/shopping/ShoppingForm.vue'
import ShoppingListCard from '@/components/shopping/ShoppingListCard.vue'
import ShoppingListForm from '@/components/shopping/ShoppingListForm.vue'
import ShoppingListsManager from '@/components/shopping/ShoppingListsManager.vue'
import ShoppingTemplatesManager from '@/components/shopping/ShoppingTemplatesManager.vue'
import BaseButton from '@/components/ui/BaseButton.vue'
import BaseEmptyState from '@/components/ui/BaseEmptyState.vue'
import BasePageHeader from '@/components/ui/BasePageHeader.vue'
import BaseSpinner from '@/components/ui/BaseSpinner.vue'
import type { ShoppingItemPayload, ShoppingListPayload } from '@/api'
import { useAuthStore } from '@/stores/auth'
import { useShoppingStore } from '@/stores/shopping'
import { useUiStore } from '@/stores/ui'
import type { ShoppingItem, ShoppingList, ShoppingTemplate } from '@/types'

const { t } = useI18n()
const auth = useAuthStore()
const shopping = useShoppingStore()
const ui = useUiStore()

const formOpen = ref(false)
const editingItem = ref<ShoppingItem | null>(null)
const formListId = ref<number | null>(null)

const listFormOpen = ref(false)

const managerOpen = ref(false)
const templateList = ref<ShoppingList | null>(null)

const formTitle = computed(() =>
  editingItem.value ? t('shopping.editItem') : t('shopping.newItem'),
)
const templateManagerTemplates = computed(() =>
  templateList.value ? shopping.templatesFor(templateList.value.id) : [],
)
const templateManagerOpenItems = computed(() =>
  templateList.value ? shopping.openItemsFor(templateList.value.id) : [],
)

onMounted(async () => {
  await shopping.fetchAll()
  if (shopping.error) ui.error(shopping.error)
})

function openCreateItem(listId: number) {
  editingItem.value = null
  formListId.value = listId
  formOpen.value = true
}

function openEditItem(item: ShoppingItem) {
  editingItem.value = item
  formListId.value = item.list_id
  formOpen.value = true
}

async function submitItem(payload: ShoppingItemPayload) {
  try {
    if (editingItem.value) {
      await shopping.updateItem(editingItem.value.id, payload)
      ui.success(t('shopping.itemUpdated'))
    } else {
      await shopping.createItem(payload)
      ui.success(t('shopping.itemCreated'))
    }
    formOpen.value = false
  } catch (error) {
    ui.error((error as Error).message)
  }
}

async function toggleItem(item: ShoppingItem) {
  try {
    await shopping.updateItem(item.id, { is_done: !item.is_done })
  } catch (error) {
    ui.error((error as Error).message)
  }
}

async function removeItem(item: ShoppingItem) {
  if (!confirm(t('shopping.itemDeleteConfirm', { name: item.name }))) return
  try {
    await shopping.removeItem(item.id)
    ui.success(t('shopping.itemDeleted'))
  } catch (error) {
    ui.error((error as Error).message)
  }
}

async function reorderItems(listId: number, itemIds: number[]) {
  try {
    await shopping.reorderItems(listId, itemIds)
  } catch (error) {
    ui.error((error as Error).message)
  }
}

function openCreateList() {
  listFormOpen.value = true
}

async function submitList(payload: ShoppingListPayload) {
  try {
    await shopping.createList(payload)
    ui.success(t('shopping.listCreated'))
    listFormOpen.value = false
  } catch (error) {
    ui.error((error as Error).message)
  }
}

async function quickCreate(name: string) {
  try {
    await shopping.createList({ name })
    ui.success(t('shopping.listCreated'))
  } catch (error) {
    ui.error((error as Error).message)
  }
}

async function renameList(list: ShoppingList, name: string) {
  try {
    await shopping.updateList(list.id, { name })
    ui.success(t('shopping.listUpdated'))
  } catch (error) {
    ui.error((error as Error).message)
  }
}

async function removeList(list: ShoppingList) {
  if (!confirm(t('shopping.listDeleteConfirm', { name: list.name }))) return
  try {
    await shopping.removeList(list.id)
    if (templateList.value?.id === list.id) templateList.value = null
    ui.success(t('shopping.listDeleted'))
  } catch (error) {
    ui.error((error as Error).message)
  }
}

async function reorderLists(listIds: number[]) {
  try {
    await shopping.reorderLists(listIds)
  } catch (error) {
    ui.error((error as Error).message)
  }
}

function openTemplates(list: ShoppingList) {
  templateList.value = list
}

async function addTemplateToList(template: ShoppingTemplate) {
  try {
    await shopping.createItem({
      list_id: template.list_id,
      name: template.name,
      is_regular: true,
    })
    ui.success(t('shopping.templateAddedToList', { name: template.name }))
  } catch (error) {
    ui.error((error as Error).message)
  }
}

async function removeTemplate(template: ShoppingTemplate) {
  if (!confirm(t('shopping.templateDeleteConfirm', { name: template.name }))) return
  try {
    await shopping.removeTemplate(template.id)
    ui.success(t('shopping.templateDeleted'))
  } catch (error) {
    ui.error((error as Error).message)
  }
}
</script>

<template>
  <div class="space-y-6">
    <BasePageHeader :title="t('shopping.title')" :subtitle="t('shopping.subtitle')">
      <BaseButton
        v-if="auth.isWriter && shopping.lists.length"
        variant="secondary"
        @click="managerOpen = true"
      >
        ⚙ {{ t('shopping.manageLists') }}
      </BaseButton>
      <BaseButton v-if="auth.isWriter" @click="openCreateList">
        ＋ {{ t('shopping.newList') }}
      </BaseButton>
    </BasePageHeader>

    <div v-if="shopping.loading" class="flex justify-center py-12">
      <BaseSpinner />
    </div>

    <BaseEmptyState
      v-else-if="!shopping.lists.length"
      icon="🛒"
      :title="t('shopping.noLists')"
      :message="t('shopping.noListsHint')"
    >
      <div v-if="auth.isWriter" class="flex flex-wrap justify-center gap-2">
        <BaseButton variant="secondary" @click="quickCreate(t('shopping.quickEinkauf'))">
          {{ t('shopping.quickEinkauf') }}
        </BaseButton>
        <BaseButton
          variant="secondary"
          @click="quickCreate(t('shopping.quickAnschaffungen'))"
        >
          {{ t('shopping.quickAnschaffungen') }}
        </BaseButton>
      </div>
    </BaseEmptyState>

    <div v-else class="grid items-start gap-5 xl:grid-cols-2">
      <ShoppingListCard
        v-for="list in shopping.sortedLists"
        :key="list.id"
        :list="list"
        :open-items="shopping.openItemsFor(list.id)"
        :done-items="shopping.doneItemsFor(list.id)"
        :templates="shopping.templatesFor(list.id)"
        :can-write="auth.isWriter"
        @add="openCreateItem(list.id)"
        @edit="openEditItem"
        @remove="removeItem"
        @toggle="toggleItem"
        @reorder="reorderItems(list.id, $event)"
        @manage-templates="openTemplates(list)"
      />
    </div>

    <ShoppingForm
      :open="formOpen"
      :lists="shopping.sortedLists"
      :templates="shopping.templates"
      :initial="editingItem"
      :list-id="formListId"
      :title="formTitle"
      @close="formOpen = false"
      @submit="submitItem"
    />

    <ShoppingListForm
      :open="listFormOpen"
      :title="t('shopping.newList')"
      @close="listFormOpen = false"
      @submit="submitList"
    />

    <ShoppingListsManager
      :open="managerOpen"
      :lists="shopping.sortedLists"
      @close="managerOpen = false"
      @rename="renameList"
      @remove="removeList"
      @reorder="reorderLists"
    />

    <ShoppingTemplatesManager
      :open="Boolean(templateList)"
      :list="templateList"
      :templates="templateManagerTemplates"
      :open-items="templateManagerOpenItems"
      @close="templateList = null"
      @add="addTemplateToList"
      @remove="removeTemplate"
    />
  </div>
</template>
