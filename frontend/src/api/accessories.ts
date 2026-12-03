// Accessory master, compatibility, standard sets and kits (DD-015).
// Writes are Store Manager / Admin only. Sales reads quote options and expands kits.
import { apiFetch } from './client'
import type { AccessoryType } from './constants'
import type {
  AccessoryImportResult,
  AccessoryInput,
  Compatibility,
  Kit,
  KitExpansion,
  KitInput,
  LinkImportResult,
  MasterHistoryEntry,
  Product,
  ProductHistoryEntry,
  ProductPage,
  QuoteOptions,
  StandardSet,
  StandardSlotInput,
} from './types'

export interface AccessoryFilters {
  q?: string
  accessory_type?: AccessoryType
  active?: boolean
  page?: number
  page_size?: number
}

function upload<T>(path: string, file: File, dryRun: boolean) {
  const form = new FormData()
  form.append('file', file)
  return apiFetch<T>(path, { method: 'POST', body: form, query: { dry_run: dryRun } })
}

export const accessoriesApi = {
  list: (filters: AccessoryFilters = {}) => apiFetch<ProductPage>('/accessories', { query: { ...filters } }),
  get: (id: string) => apiFetch<Product>(`/accessories/${id}`),
  history: (id: string) => apiFetch<ProductHistoryEntry[]>(`/accessories/${id}/history`),
  create: (body: AccessoryInput) => apiFetch<Product>('/accessories', { method: 'POST', body }),
  update: (id: string, body: Partial<Omit<AccessoryInput, 'code'>>) =>
    apiFetch<Product>(`/accessories/${id}`, { method: 'PATCH', body }),
  setActive: (id: string, active: boolean) =>
    apiFetch<Product>(`/accessories/${id}/${active ? 'activate' : 'deactivate'}`, { method: 'POST' }),
  import: (file: File, dryRun: boolean) => upload<AccessoryImportResult>('/accessories/import', file, dryRun),
  export: () => apiFetch<Response>('/accessories/export', { raw: true }),
  importCompatibility: (file: File, dryRun: boolean) =>
    upload<LinkImportResult>('/accessories/compatibility/import', file, dryRun),
  exportCompatibility: () => apiFetch<Response>('/accessories/compatibility/export', { raw: true }),

  compatibility: (modelId: string) => apiFetch<Compatibility>(`/products/${modelId}/compatibility`),
  setCompatibility: (modelId: string, accessoryIds: string[]) =>
    apiFetch<Compatibility>(`/products/${modelId}/compatibility`, { method: 'PUT', body: { accessory_ids: accessoryIds } }),
  standardSet: (modelId: string) => apiFetch<StandardSet>(`/products/${modelId}/standard-set`),
  setStandardSet: (modelId: string, slots: StandardSlotInput[]) =>
    apiFetch<StandardSet>(`/products/${modelId}/standard-set`, { method: 'PUT', body: { slots } }),
  modelHistory: (modelId: string) => apiFetch<MasterHistoryEntry[]>(`/products/${modelId}/accessory-history`),
  quoteOptions: (productId: string) => apiFetch<QuoteOptions>(`/products/${productId}/quote-options`),
}

export const kitsApi = {
  list: (active?: boolean) => apiFetch<Kit[]>('/kits', { query: { active } }),
  get: (id: string) => apiFetch<Kit>(`/kits/${id}`),
  create: (body: KitInput) => apiFetch<Kit>('/kits', { method: 'POST', body }),
  update: (id: string, body: Partial<KitInput>) => apiFetch<Kit>(`/kits/${id}`, { method: 'PATCH', body }),
  setActive: (id: string, active: boolean) =>
    apiFetch<Kit>(`/kits/${id}/${active ? 'activate' : 'deactivate'}`, { method: 'POST' }),
  history: (id: string) => apiFetch<MasterHistoryEntry[]>(`/kits/${id}/history`),
  expand: (id: string, units: number, linkKey?: string) =>
    apiFetch<KitExpansion>(`/kits/${id}/expand`, { method: 'POST', body: { units, link_key: linkKey ?? null } }),
}

/** Every accessory (all pages), for pickers on the master screens. */
export async function loadAllAccessories(active?: boolean): Promise<Product[]> {
  const all: Product[] = []
  for (let page = 1; ; page++) {
    const result = await accessoriesApi.list({ active, page, page_size: 200 })
    all.push(...result.items)
    if (all.length >= result.total || result.items.length === 0) return all
  }
}

/** Save an Excel export (accessories or compatibility) as a file. */
export async function downloadExport(load: () => Promise<Response>, name: string) {
  const response = await load()
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = `${name}-${new Date().toISOString().slice(0, 10)}.xlsx`
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

// DD-015 (Phase 6c): the quotation form reads a model's quote options once per page load.
// They only fill the form; every line keeps its own snapshot.
const quoteOptionsCache = new Map<string, Promise<QuoteOptions>>()

export function loadQuoteOptions(productId: string): Promise<QuoteOptions> {
  let pending = quoteOptionsCache.get(productId)
  if (!pending) {
    pending = accessoriesApi.quoteOptions(productId)
    // A failed request is retried the next time.
    pending.catch(() => quoteOptionsCache.delete(productId))
    quoteOptionsCache.set(productId, pending)
  }
  return pending
}
