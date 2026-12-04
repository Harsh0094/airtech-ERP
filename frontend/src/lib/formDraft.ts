// DD-020: a local copy of an unsaved form, so an expired session (401) never loses work.
// Kept in localStorage per user and per form (it survives closing the tab), dropped after
// 7 days, and cleared on a successful save, on Discard and on a confirmed Cancel.
// Pure helpers taking the storage as an argument, so node --test can run them.

export const DRAFT_PREFIX = 'airtech.draft.'
export const DRAFT_MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000

/** The subset of Storage the helpers use (localStorage in the app, a Map-backed fake in tests). */
export interface DraftStore {
  getItem(key: string): string | null
  setItem(key: string, value: string): void
  removeItem(key: string): void
  readonly length: number
  key(index: number): string | null
}

export interface FormDraft<T> {
  values: T
  /** ms since epoch. */
  savedAt: number
  /** Edit forms: the server copy's updated_at when the form was opened. */
  base: string | null
}

/** "quotation:new:<enquiryId>" / "quotation:edit:<quotationId>". */
export const quotationDraftKey = (mode: 'new' | 'edit', id: string) => `quotation:${mode}:${id}`

export const draftStorageKey = (userId: string, formKey: string) => `${DRAFT_PREFIX}${userId}.${formKey}`

export function saveDraft<T>(
  store: DraftStore,
  userId: string,
  formKey: string,
  values: T,
  base: string | null = null,
  now = Date.now(),
) {
  const draft: FormDraft<T> = { values, savedAt: now, base }
  try {
    store.setItem(draftStorageKey(userId, formKey), JSON.stringify(draft))
  } catch {
    // Storage full or blocked: the form itself still works.
  }
}

/** The stored draft, or null when there is none, it is unreadable or older than 7 days. */
export function loadDraft<T>(store: DraftStore, userId: string, formKey: string, now = Date.now()): FormDraft<T> | null {
  const key = draftStorageKey(userId, formKey)
  const raw = store.getItem(key)
  if (!raw) return null
  try {
    const draft = JSON.parse(raw) as FormDraft<T>
    if (typeof draft.savedAt !== 'number' || now - draft.savedAt > DRAFT_MAX_AGE_MS || draft.values == null) {
      store.removeItem(key)
      return null
    }
    return { values: draft.values, savedAt: draft.savedAt, base: draft.base ?? null }
  } catch {
    store.removeItem(key)
    return null
  }
}

export function clearDraft(store: DraftStore, userId: string, formKey: string) {
  store.removeItem(draftStorageKey(userId, formKey))
}

/** Every draft key in the store (any user). */
function draftKeys(store: DraftStore) {
  const keys: string[] = []
  for (let i = 0; i < store.length; i++) {
    const key = store.key(i)
    if (key?.startsWith(DRAFT_PREFIX)) keys.push(key)
  }
  return keys
}

/** Drop drafts older than 7 days (or unreadable). Returns how many are left. */
export function pruneDrafts(store: DraftStore, now = Date.now()) {
  let left = 0
  for (const key of draftKeys(store)) {
    try {
      const draft = JSON.parse(store.getItem(key) ?? '') as FormDraft<unknown>
      if (typeof draft.savedAt === 'number' && now - draft.savedAt <= DRAFT_MAX_AGE_MS) {
        left += 1
        continue
      }
    } catch {
      // unreadable: removed below
    }
    store.removeItem(key)
  }
  return left
}

/** True when a draft differs from the values the form opened with. */
export const differs = (a: unknown, b: unknown) => JSON.stringify(a) !== JSON.stringify(b)
