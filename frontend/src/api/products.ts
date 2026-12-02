// Product master (DD-010): Store Manager and Admin only.
import { apiFetch } from './client'
import type {
  Product,
  ProductCategory,
  ProductHistoryEntry,
  ProductImportResult,
  ProductInput,
  ProductPage,
} from './types'

export interface ProductFilters {
  q?: string
  category_id?: string
  active?: boolean
  price_missing?: boolean
  page?: number
  page_size?: number
}

export const productsApi = {
  list: (filters: ProductFilters = {}) => apiFetch<ProductPage>('/products', { query: { ...filters } }),
  categories: () => apiFetch<ProductCategory[]>('/products/categories'),
  get: (id: string) => apiFetch<Product>(`/products/${id}`),
  history: (id: string) => apiFetch<ProductHistoryEntry[]>(`/products/${id}/history`),
  create: (body: ProductInput) => apiFetch<Product>('/products', { method: 'POST', body }),
  update: (id: string, body: Partial<ProductInput>) => apiFetch<Product>(`/products/${id}`, { method: 'PATCH', body }),
  setActive: (id: string, active: boolean) =>
    apiFetch<Product>(`/products/${id}/${active ? 'activate' : 'deactivate'}`, { method: 'POST' }),
  import: (file: File, dryRun: boolean) => {
    const form = new FormData()
    form.append('file', file)
    return apiFetch<ProductImportResult>('/products/import', { method: 'POST', body: form, query: { dry_run: dryRun } })
  },
  export: () => apiFetch<Response>('/products/export', { raw: true }),
}

/** Save the Excel export as a file. */
export async function downloadProductsExport() {
  const response = await productsApi.export()
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = `products-${new Date().toISOString().slice(0, 10)}.xlsx`
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}
