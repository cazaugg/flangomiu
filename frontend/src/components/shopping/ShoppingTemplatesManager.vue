<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseIconButton from '@/components/ui/BaseIconButton.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import type { ShoppingItem, ShoppingList, ShoppingTemplate } from '@/types'

const props = defineProps<{
  open: boolean
  list: ShoppingList | null
  templates: ShoppingTemplate[]
  openItems: ShoppingItem[]
}>()

const emit = defineEmits<{
  close: []
  add: [ShoppingTemplate]
  remove: [ShoppingTemplate]
}>()
const { t } = useI18n()

const ordered = computed(() =>
  [...props.templates].sort((a, b) => a.name.localeCompare(b.name, 'de')),
)

const title = computed(() =>
  t('shopping.templatesTitle', { list: props.list?.name ?? '' }),
)

function isOnList(template: ShoppingTemplate) {
  const name = template.name.toLocaleLowerCase('de')
  return props.openItems.some(
    (item) => item.name.toLocaleLowerCase('de') === name,
  )
}

</script>

<template>
  <BaseModal :open="open" :title="title" @close="emit('close')">
    <div class="space-y-3">
      <p class="text-xs text-stone-400">{{ t('shopping.templatesHint') }}</p>

      <div v-if="ordered.length" class="space-y-1.5">
        <div
          v-for="template in ordered"
          :key="template.id"
          class="surface-card flex items-center gap-3 rounded-2xl px-3 py-2.5"
        >
          <span class="text-sm text-flamingo-500">★</span>
          <p class="min-w-0 flex-1 truncate text-sm text-stone-900">
            {{ template.name }}
          </p>
          <button
            type="button"
            class="inline-flex h-8 shrink-0 items-center gap-1 rounded-full px-2.5 text-xs font-medium transition focus:outline-none focus-visible:ring-2 focus-visible:ring-flamingo-400/50 disabled:cursor-not-allowed"
            :class="
              isOnList(template)
                ? 'bg-sand-100 text-stone-400'
                : 'bg-flamingo-100 text-flamingo-700 hover:bg-flamingo-200'
            "
            :disabled="isOnList(template)"
            :aria-label="
              isOnList(template)
                ? t('shopping.alreadyOnList', { name: template.name })
                : t('shopping.addTemplateToList', { name: template.name })
            "
            :title="
              isOnList(template)
                ? t('shopping.alreadyOnList', { name: template.name })
                : t('shopping.addTemplateToList', { name: template.name })
            "
            @click="emit('add', template)"
          >
            {{ isOnList(template) ? '✓' : '＋' }}
            {{ isOnList(template) ? t('shopping.onList') : t('shopping.addToList') }}
          </button>
          <BaseIconButton
            :label="t('shopping.deleteTemplate')"
            @click="emit('remove', template)"
          >
            🗑
          </BaseIconButton>
        </div>
      </div>

      <p
        v-else
        class="rounded-2xl border border-dashed border-sand-300 px-4 py-8 text-center text-sm text-stone-400"
      >
        {{ t('shopping.templatesEmpty') }}
      </p>

      <div class="flex justify-end pt-2">
        <BaseButton variant="ghost" @click="emit('close')">
          {{ t('common.close') }}
        </BaseButton>
      </div>
    </div>
  </BaseModal>
</template>
