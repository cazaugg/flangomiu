import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { authApi } from '@/api'
import type { User } from '@/types'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const ready = ref(false)
  const immichEnabled = ref(false)

  const isAuthenticated = computed(() => user.value !== null)
  const isAdmin = computed(() => user.value?.role === 'admin')
  const isWriter = computed(() => user.value?.role === 'admin' || user.value?.role === 'write')
  const canUseImmich = computed(() => isWriter.value && immichEnabled.value)
  const displayName = computed(() => user.value?.name || user.value?.username || '')

  async function fetchMe() {
    try {
      const { user: current, immich } = await authApi.me()
      user.value = current
      immichEnabled.value = Boolean(immich?.enabled)
    } catch {
      user.value = null
      immichEnabled.value = false
    } finally {
      ready.value = true
    }
  }

  async function login(username: string, password: string) {
    const { user: current, immich } = await authApi.login(username, password)
    user.value = current
    immichEnabled.value = Boolean(immich?.enabled)
  }

  async function logout() {
    try {
      await authApi.logout()
    } finally {
      user.value = null
      immichEnabled.value = false
    }
  }

  async function changePassword(currentPassword: string, newPassword: string) {
    await authApi.changePassword(currentPassword, newPassword)
  }

  return {
    user,
    ready,
    isAuthenticated,
    isWriter,
    isAdmin,
    canUseImmich,
    displayName,
    fetchMe,
    login,
    logout,
    changePassword,
  }
})
