import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import {
  shoppingApi,
  type ShoppingItemPayload,
  type ShoppingListPayload,
} from '@/api'
import type { ShoppingItem, ShoppingList, ShoppingTemplate } from '@/types'

function sortLists(a: ShoppingList, b: ShoppingList) {
  return (a.position - b.position) || (a.id - b.id)
}

function sortItems(a: ShoppingItem, b: ShoppingItem) {
  return (a.position - b.position) || (a.id - b.id)
}

export const useShoppingStore = defineStore('shopping', () => {
  const lists = ref<ShoppingList[]>([])
  const items = ref<ShoppingItem[]>([])
  const templates = ref<ShoppingTemplate[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)

  const sortedLists = computed(() => [...lists.value].sort(sortLists))

  function itemsFor(listId: number) {
    return items.value.filter((item) => item.list_id === listId).sort(sortItems)
  }

  function openItemsFor(listId: number) {
    return itemsFor(listId).filter((item) => !item.is_done)
  }

  function doneItemsFor(listId: number) {
    return itemsFor(listId).filter((item) => item.is_done)
  }

  function templatesFor(listId: number) {
    return templates.value
      .filter((template) => template.list_id === listId)
      .sort((a, b) => a.name.localeCompare(b.name, 'de'))
  }

  function refreshCounts() {
    for (const list of lists.value) {
      const listItems = items.value.filter((item) => item.list_id === list.id)
      list.item_count = listItems.length
      list.open_count = listItems.filter((item) => !item.is_done).length
      list.template_count = templates.value.filter(
        (template) => template.list_id === list.id,
      ).length
    }
  }

  function upsertTemplate(template: ShoppingTemplate) {
    const index = templates.value.findIndex((entry) => entry.id === template.id)
    if (index >= 0) templates.value[index] = template
    else templates.value.push(template)
  }

  function applyList(list: ShoppingList) {
    const index = lists.value.findIndex((entry) => entry.id === list.id)
    if (index >= 0) lists.value[index] = list
    else lists.value.push(list)
  }

  async function fetchAll() {
    loading.value = true
    error.value = null
    try {
      const bundle = await shoppingApi.bundle()
      lists.value = bundle.lists
      items.value = bundle.items
      templates.value = bundle.templates
    } catch (e) {
      error.value = (e as Error).message
    } finally {
      loading.value = false
    }
  }

  async function createList(payload: ShoppingListPayload) {
    const { list } = await shoppingApi.createList(payload)
    applyList(list)
    refreshCounts()
    return list
  }

  async function updateList(id: number, payload: ShoppingListPayload) {
    const { list } = await shoppingApi.updateList(id, payload)
    applyList(list)
    refreshCounts()
    return list
  }

  async function removeList(id: number) {
    await shoppingApi.removeList(id)
    lists.value = lists.value.filter((list) => list.id !== id)
    items.value = items.value.filter((item) => item.list_id !== id)
    templates.value = templates.value.filter((template) => template.list_id !== id)
  }

  async function reorderLists(orderedIds: number[]) {
    const previous = lists.value.map((list) => ({ ...list }))
    const byId = new Map(lists.value.map((list) => [list.id, list]))
    const ordered = orderedIds
      .map((id) => byId.get(id))
      .filter((list): list is ShoppingList => Boolean(list))
    const supplied = new Set(orderedIds)
    const rest = lists.value
      .filter((list) => !supplied.has(list.id))
      .sort(sortLists)

    ;[...ordered, ...rest].forEach((list, index) => {
      list.position = index
    })

    try {
      const { lists: updated } = await shoppingApi.reorderLists(orderedIds)
      lists.value = updated
    } catch (e) {
      lists.value = previous
      throw e
    }
  }

  async function createItem(payload: ShoppingItemPayload) {
    const { item, template } = await shoppingApi.createItem(payload)
    items.value.push(item)
    if (template) upsertTemplate(template)
    refreshCounts()
    return item
  }

  async function updateItem(id: number, payload: ShoppingItemPayload) {
    const { item, template } = await shoppingApi.updateItem(id, payload)
    const index = items.value.findIndex((entry) => entry.id === id)
    if (index >= 0) items.value[index] = item
    if (template) upsertTemplate(template)
    refreshCounts()
    return item
  }

  async function removeItem(id: number) {
    await shoppingApi.removeItem(id)
    items.value = items.value.filter((item) => item.id !== id)
    refreshCounts()
  }

  async function reorderItems(listId: number, orderedIds: number[]) {
    const previous = items.value.map((item) => ({ ...item }))
    const listItems = items.value.filter((item) => item.list_id === listId)
    const byId = new Map(listItems.map((item) => [item.id, item]))
    const ordered = orderedIds
      .map((id) => byId.get(id))
      .filter((item): item is ShoppingItem => Boolean(item))
    const supplied = new Set(orderedIds)
    const rest = listItems.filter((item) => !supplied.has(item.id)).sort(sortItems)

    const positions = new Map<number, number>()
    ;[...ordered, ...rest].forEach((item, index) => positions.set(item.id, index))
    items.value = items.value.map((item) =>
      positions.has(item.id)
        ? { ...item, position: positions.get(item.id) as number }
        : item,
    )

    try {
      const { items: updated } = await shoppingApi.reorderItems(listId, orderedIds)
      const updatedById = new Map(updated.map((item) => [item.id, item]))
      items.value = items.value.map((item) => updatedById.get(item.id) ?? item)
    } catch (e) {
      items.value = previous
      throw e
    }
  }

  async function removeTemplate(id: number) {
    await shoppingApi.removeTemplate(id)
    templates.value = templates.value.filter((template) => template.id !== id)
    refreshCounts()
  }

  return {
    lists,
    sortedLists,
    items,
    templates,
    loading,
    error,
    itemsFor,
    openItemsFor,
    doneItemsFor,
    templatesFor,
    fetchAll,
    createList,
    updateList,
    removeList,
    reorderLists,
    createItem,
    updateItem,
    removeItem,
    reorderItems,
    removeTemplate,
  }
})
