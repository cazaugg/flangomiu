import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { peopleApi, type AccountPayload, type PersonPayload } from '@/api'
import type { Person } from '@/types'

export const usePeopleStore = defineStore('people', () => {
  const items = ref<Person[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)

  const sorted = computed(() => [...items.value].sort((a, b) => a.name.localeCompare(b.name, 'de')))

  function upsert(person: Person) {
    const index = items.value.findIndex((item) => item.id === person.id)
    if (index >= 0) items.value[index] = person
    else items.value.push(person)
  }

  async function fetchAll() {
    loading.value = true
    error.value = null
    try {
      items.value = (await peopleApi.list()).items
    } catch (e) {
      error.value = (e as Error).message
    } finally {
      loading.value = false
    }
  }

  async function create(payload: PersonPayload) {
    const { person } = await peopleApi.create(payload)
    upsert(person)
    return person
  }

  async function update(id: number, payload: PersonPayload) {
    const { person } = await peopleApi.update(id, payload)
    upsert(person)
    return person
  }

  async function remove(id: number) {
    await peopleApi.remove(id)
    items.value = items.value.filter((item) => item.id !== id)
  }

  async function createAccount(id: number, payload: AccountPayload) {
    const { person } = await peopleApi.createAccount(id, payload)
    upsert(person)
    return person
  }

  async function updateAccount(id: number, payload: Partial<AccountPayload>) {
    const { person } = await peopleApi.updateAccount(id, payload)
    upsert(person)
    return person
  }

  async function removeAccount(id: number) {
    const { person } = await peopleApi.removeAccount(id)
    upsert(person)
    return person
  }

  async function resetAccountPassword(id: number, password: string) {
    await peopleApi.resetAccountPassword(id, password)
  }

  return {
    items,
    sorted,
    loading,
    error,
    fetchAll,
    create,
    update,
    remove,
    createAccount,
    updateAccount,
    removeAccount,
    resetAccountPassword,
  }
})
