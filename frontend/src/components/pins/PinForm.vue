<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import TagInput from './TagInput.vue'
import BaseButton from '@/components/ui/BaseButton.vue'
import BaseChip from '@/components/ui/BaseChip.vue'
import BaseField from '@/components/ui/BaseField.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import BaseTextarea from '@/components/ui/BaseTextarea.vue'
import ImageUploader from '@/components/images/ImageUploader.vue'
import { immichApi, type PinPayload } from '@/api'
import { useAuthStore } from '@/stores/auth'
import type { Person, PinItem } from '@/types'

const props = defineProps<{
  open: boolean
  initial?: PinItem | null
  people: Person[]
  suggestions?: string[]
  title: string
  submitLabel?: string
}>()

const emit = defineEmits<{ close: []; submit: [PinPayload, File | null] }>()

const { t } = useI18n()
const auth = useAuthStore()

const form = reactive({
  author: '',
  text: '',
  tags: [] as string[],
  people_ids: [] as number[],
  removeImage: false,
  file: null as File | null,
  immichAssetId: '' as string,
  preview: null as string | null,
})

let objectUrl: string | null = null

function clearPreview() {
  if (objectUrl) {
    URL.revokeObjectURL(objectUrl)
    objectUrl = null
  }
  form.preview = null
}

watch(
  () => [props.open, props.initial],
  () => {
    clearPreview()
    form.author = props.initial?.author ?? ''
    form.text = props.initial?.text ?? ''
    form.tags = props.initial?.tags.map((tag) => tag.name) ?? []
    form.people_ids = props.initial?.people.map((person) => person.id) ?? []
    form.removeImage = false
    form.file = null
    form.immichAssetId = ''
  },
  { immediate: true },
)

onBeforeUnmount(clearPreview)

const currentImage = computed(() =>
  form.preview ?? (form.removeImage ? null : (props.initial?.image?.thumb ?? null)),
)
const hasImage = computed(() => Boolean(form.preview || (props.initial?.image && !form.removeImage)))
const canSubmit = computed(() => Boolean(form.text.trim() || hasImage.value))

function onFiles(files: File[]) {
  const file = files[0]
  if (!file) return
  clearPreview()
  objectUrl = URL.createObjectURL(file)
  form.preview = objectUrl
  form.file = file
  form.immichAssetId = ''
  form.removeImage = false
}

function onImmich(assetIds: string[]) {
  const assetId = assetIds[0]
  if (!assetId) return
  clearPreview()
  form.preview = immichApi.thumbUrl(assetId)
  form.immichAssetId = assetId
  form.file = null
  form.removeImage = false
}

function removeImage() {
  clearPreview()
  form.file = null
  form.immichAssetId = ''
  form.removeImage = Boolean(props.initial?.image)
}

function togglePerson(id: number) {
  form.people_ids = form.people_ids.includes(id)
    ? form.people_ids.filter((value) => value !== id)
    : [...form.people_ids, id]
}

function submit() {
  if (!canSubmit.value) return
  emit(
    'submit',
    {
      author: form.author.trim(),
      text: form.text.trim(),
      tags: form.tags,
      people_ids: form.people_ids,
      remove_image: form.removeImage,
      immich_asset_id: form.immichAssetId || undefined,
    },
    form.file,
  )
}
</script>

<template>
  <BaseModal :open="open" :title="title" @close="emit('close')">
    <form class="space-y-4" @submit.prevent="submit">
      <BaseField :label="t('pinboard.author')" :hint="t('pinboard.authorHint')">
        <BaseInput v-model="form.author" :placeholder="t('pinboard.authorPlaceholder')" />
      </BaseField>

      <BaseField :label="t('pinboard.text')" :hint="t('pinboard.textHint')">
        <BaseTextarea
          v-model="form.text"
          :rows="4"
          :placeholder="t('pinboard.textPlaceholder')"
        />
      </BaseField>

      <BaseField :label="t('pinboard.tags')" :hint="t('pinboard.tagsHint')">
        <TagInput v-model="form.tags" :suggestions="suggestions" />
      </BaseField>

      <BaseField :label="t('pinboard.assignedPeople')" :hint="t('pinboard.assignedPeopleHint')">
        <div class="flex flex-wrap gap-2">
          <BaseChip
            v-for="person in people"
            :key="person.id"
            :active="form.people_ids.includes(person.id)"
            @toggle="togglePerson(person.id)"
          >
            {{ person.name }}
          </BaseChip>
          <span v-if="!people.length" class="text-sm text-stone-400">
            {{ t('pinboard.noPeople') }}
          </span>
        </div>
      </BaseField>

      <BaseField :label="t('pinboard.image')" :hint="t('pinboard.imageHint')">
        <div v-if="currentImage" class="relative overflow-hidden rounded-2xl border border-sand-200">
          <img :src="currentImage" alt="" class="h-36 w-full object-cover" />
          <button
            type="button"
            class="absolute right-2 top-2 rounded-full bg-white/90 px-3 py-1 text-xs font-medium text-clay-700 shadow transition hover:bg-white"
            @click="removeImage"
          >
            {{ t('pinboard.removeImage') }}
          </button>
        </div>
        <ImageUploader
          v-else
          :immich="auth.canUseImmich"
          immich-single
          @files="onFiles"
          @immich="onImmich"
        />
      </BaseField>

      <div class="flex justify-end gap-2 pt-2">
        <BaseButton variant="ghost" @click="emit('close')">{{ t('common.cancel') }}</BaseButton>
        <BaseButton type="submit" :disabled="!canSubmit">
          {{ submitLabel ?? t('common.save') }}
        </BaseButton>
      </div>
    </form>
  </BaseModal>
</template>
