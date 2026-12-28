import type {
  DiaryYear,
  EventItem,
  EventKind,
  ImmichAsset,
  KnowledgeEntry,
  Person,
  Picture,
  PinItem,
  ShoppingItem,
  ShoppingList,
  ShoppingTemplate,
  Subject,
  User,
  UserRole,
} from '@/types'
import { api } from './client'

function qs(params?: Record<string, string | number | undefined>): string {
  if (!params) return ''
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') search.set(key, String(value))
  }
  const query = search.toString()
  return query ? `?${query}` : ''
}

export interface EventPayload {
  title?: string
  kind?: EventKind
  description?: string
  location?: string
  start?: string | null
  stop?: string | null
  all_day?: boolean
  private?: boolean
  cover_picture_id?: number | null
  people_ids?: number[]
  picture_ids?: number[]
}

export interface ShoppingListPayload {
  name?: string
}

export interface ShoppingItemPayload {
  list_id?: number
  name?: string
  quantity?: string
  note?: string
  is_done?: boolean
  is_regular?: boolean
}

export interface ShoppingBundle {
  lists: ShoppingList[]
  items: ShoppingItem[]
  templates: ShoppingTemplate[]
}

export interface PersonPayload {
  name: string
  description?: string
  birthday?: string | null
  picture_id?: number | null
}

export interface AccountPayload {
  username: string
  password?: string
  role: UserRole
}

/** Person fields plus an optional account, as submitted by the combined
 * person editor (admins may create/change a login in the same save). */
export interface PersonSubmitPayload extends PersonPayload {
  account?: AccountPayload
}

export interface PinPayload {
  author?: string
  text?: string
  tags?: string[]
  people_ids?: number[]
  remove_image?: boolean
  immich_asset_id?: string
}

function pinForm(payload: PinPayload, file?: File | null): FormData {
  const form = new FormData()
  form.append('author', payload.author ?? '')
  form.append('text', payload.text ?? '')
  form.append('tags', (payload.tags ?? []).join(','))
  form.append('people_ids', (payload.people_ids ?? []).join(','))
  if (payload.remove_image) form.append('remove_image', '1')
  if (payload.immich_asset_id) form.append('immich_asset_id', payload.immich_asset_id)
  if (file) form.append('file', file)
  return form
}

export const versionApi = {
  get: () => api.get<{ version: string; commit: string }>('/version'),
}

export const authApi = {
  me: () => api.get<{ user: User | null; immich?: { enabled: boolean } }>('/auth/me'),
  login: (username: string, password: string) =>
    api.post<{ user: User; immich?: { enabled: boolean } }>('/auth/login', {
      username,
      password,
    }),
  logout: () => api.post<{ ok: boolean }>('/auth/logout'),
  changePassword: (currentPassword: string, newPassword: string) =>
    api.put<{ ok: boolean }>('/auth/password', {
      current_password: currentPassword,
      new_password: newPassword,
    }),
}

export const eventsApi = {
  list: (params?: { kind?: string; from?: string; to?: string }) =>
    api.get<{ items: EventItem[] }>(`/events${qs(params)}`),
  get: (id: number | string) => api.get<{ event: EventItem }>(`/events/${id}`),
  create: (payload: EventPayload) => api.post<{ event: EventItem }>('/events', payload),
  update: (id: number | string, payload: EventPayload) =>
    api.put<{ event: EventItem }>(`/events/${id}`, payload),
  remove: (id: number | string) => api.del<{ ok: boolean }>(`/events/${id}`),
  uploadPictures: (id: number | string, files: File[]) => {
    const form = new FormData()
    files.forEach((file) => form.append('files', file))
    return api.post<{ event: EventItem }>(`/events/${id}/pictures`, form)
  },
  importPictures: (id: number | string, assetIds: string[]) =>
    api.post<{ event: EventItem }>(`/events/${id}/pictures/immich`, {
      asset_ids: assetIds,
    }),
  removePicture: (eventId: number | string, pictureId: number) =>
    api.del<{ event: EventItem }>(`/events/${eventId}/pictures/${pictureId}`),
  reorderPictures: (eventId: number | string, pictureIds: number[]) =>
    api.put<{ event: EventItem }>(`/events/${eventId}/pictures/order`, {
      picture_ids: pictureIds,
    }),
}

export const peopleApi = {
  list: () => api.get<{ items: Person[] }>('/people'),
  create: (payload: PersonPayload) => api.post<{ person: Person }>('/people', payload),
  update: (id: number, payload: PersonPayload) =>
    api.put<{ person: Person }>(`/people/${id}`, payload),
  remove: (id: number) => api.del<{ ok: boolean }>(`/people/${id}`),
  createAccount: (id: number, payload: AccountPayload) =>
    api.post<{ person: Person }>(`/people/${id}/account`, payload),
  updateAccount: (id: number, payload: Partial<AccountPayload>) =>
    api.put<{ person: Person }>(`/people/${id}/account`, payload),
  removeAccount: (id: number) => api.del<{ person: Person }>(`/people/${id}/account`),
  resetAccountPassword: (id: number, password: string) =>
    api.put<{ person: Person }>(`/people/${id}/account/password`, { password }),
}

export const tasksApi = {
  list: (status: 'all' | 'open' | 'done' = 'all') =>
    api.get<{ items: EventItem[] }>(`/tasks${qs({ status })}`),
  create: (payload: EventPayload) => api.post<{ task: EventItem }>('/tasks', payload),
  update: (id: number | string, payload: EventPayload) =>
    api.put<{ task: EventItem }>(`/tasks/${id}`, payload),
  remove: (id: number | string) => api.del<{ ok: boolean }>(`/tasks/${id}`),
}

export const shoppingApi = {
  bundle: () => api.get<ShoppingBundle>('/shopping'),
  createList: (payload: ShoppingListPayload) =>
    api.post<{ list: ShoppingList }>('/shopping/lists', payload),
  updateList: (id: number, payload: ShoppingListPayload) =>
    api.put<{ list: ShoppingList }>(`/shopping/lists/${id}`, payload),
  removeList: (id: number) => api.del<{ ok: boolean }>(`/shopping/lists/${id}`),
  reorderLists: (listIds: number[]) =>
    api.put<{ lists: ShoppingList[] }>('/shopping/lists/order', { list_ids: listIds }),
  createItem: (payload: ShoppingItemPayload) =>
    api.post<{ item: ShoppingItem; template: ShoppingTemplate | null }>(
      '/shopping/items',
      payload,
    ),
  updateItem: (id: number, payload: ShoppingItemPayload) =>
    api.put<{ item: ShoppingItem; template: ShoppingTemplate | null }>(
      `/shopping/items/${id}`,
      payload,
    ),
  removeItem: (id: number) => api.del<{ ok: boolean }>(`/shopping/items/${id}`),
  reorderItems: (listId: number, itemIds: number[]) =>
    api.put<{ items: ShoppingItem[] }>('/shopping/items/order', {
      list_id: listId,
      item_ids: itemIds,
    }),
  templates: (listId?: number) =>
    api.get<{ items: ShoppingTemplate[] }>(`/shopping/templates${qs({ list_id: listId })}`),
  removeTemplate: (id: number) => api.del<{ ok: boolean }>(`/shopping/templates/${id}`),
}

export const calendarApi = {
  range: (start: string, end: string) =>
    api.get<{ items: EventItem[] }>(`/calendar${qs({ start, end })}`),
}

export const diaryApi = {
  year: (year: number) => api.get<{ year: number; items: EventItem[] }>(`/diary${qs({ year })}`),
  years: () => api.get<{ items: DiaryYear[] }>('/diary/years'),
}

export const pinsApi = {
  list: () => api.get<{ items: PinItem[] }>('/pins'),
  create: (payload: PinPayload, file?: File | null) =>
    api.post<{ pin: PinItem }>('/pins', pinForm(payload, file)),
  update: (id: number, payload: PinPayload, file?: File | null) =>
    api.put<{ pin: PinItem }>(`/pins/${id}`, pinForm(payload, file)),
  remove: (id: number) => api.del<{ ok: boolean }>(`/pins/${id}`),
}

export const immichApi = {
  assets: (params?: { q?: string; page?: number; from?: string; to?: string }) =>
    api.get<{ items: ImmichAsset[]; hasMore: boolean }>(`/immich/assets${qs(params)}`),
  thumbUrl: (assetId: string) => `/api/immich/thumb/${encodeURIComponent(assetId)}`,
  importPictures: (assetIds: string[]) =>
    api.post<{ pictures: Picture[] }>('/pictures/immich', { asset_ids: assetIds }),
}

export const picturesApi = {
  list: () => api.get<{ items: Picture[] }>('/pictures'),
  upload: (file: File, name?: string, description?: string) => {
    const form = new FormData()
    form.append('file', file)
    if (name) form.append('name', name)
    if (description) form.append('description', description)
    return api.post<{ picture: Picture }>('/pictures', form)
  },
  update: (id: number, payload: { name?: string; description?: string }) =>
    api.patch<{ picture: Picture }>(`/pictures/${id}`, payload),
  remove: (id: number) => api.del<{ ok: boolean }>(`/pictures/${id}`),
}

export interface SubjectPayload {
  name: string
  description?: string
  position?: number
}

export interface KnowledgeEntryPayload {
  title: string
  subject_id: number
  content?: string
}

export const knowledgeApi = {
  subjects: () => api.get<{ items: Subject[] }>('/knowledge/subjects'),
  subject: (id: number) => api.get<{ subject: Subject }>(`/knowledge/subjects/${id}`),
  createSubject: (payload: SubjectPayload) =>
    api.post<{ subject: Subject }>('/knowledge/subjects', payload),
  updateSubject: (id: number, payload: Partial<SubjectPayload>) =>
    api.put<{ subject: Subject }>(`/knowledge/subjects/${id}`, payload),
  removeSubject: (id: number) => api.del<{ ok: boolean }>(`/knowledge/subjects/${id}`),
  entries: (params?: { subject_id?: number; q?: string }) =>
    api.get<{ items: KnowledgeEntry[] }>(`/knowledge/entries${qs(params)}`),
  entry: (id: number) => api.get<{ entry: KnowledgeEntry }>(`/knowledge/entries/${id}`),
  createEntry: (payload: KnowledgeEntryPayload) =>
    api.post<{ entry: KnowledgeEntry }>('/knowledge/entries', payload),
  updateEntry: (id: number, payload: Partial<KnowledgeEntryPayload>) =>
    api.put<{ entry: KnowledgeEntry }>(`/knowledge/entries/${id}`, payload),
  removeEntry: (id: number) => api.del<{ ok: boolean }>(`/knowledge/entries/${id}`),
}
