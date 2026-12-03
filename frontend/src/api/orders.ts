import { apiFetch } from './client'
import type { SorStatus } from './constants'
import type {
  DeliveryCreate,
  OrderHistoryRow,
  PurchaseDocument,
  PurchaseDocumentCreate,
  Sor,
  SorCreate,
  SorReview,
} from './types'

export const ordersApi = {
  purchaseDocuments: (enquiryId?: string) =>
    apiFetch<PurchaseDocument[]>('/orders/purchase-documents', { query: { enquiry_id: enquiryId } }),
  registerPurchaseDocument: (body: PurchaseDocumentCreate) =>
    apiFetch<PurchaseDocument>('/orders/purchase-documents', { method: 'POST', body }),
  sors: (query: { status?: SorStatus; enquiry_id?: string } = {}) => apiFetch<Sor[]>('/orders/sor', { query }),
  /** The backend has no single-SOR endpoint, so find it in the list. */
  sor: async (id: string) => {
    const all = await apiFetch<Sor[]>('/orders/sor')
    return all.find((s) => s.record_id === id) ?? null
  },
  createSor: (body: SorCreate) => apiFetch<Sor>('/orders/sor', { method: 'POST', body }),
  reviewSor: (id: string, body: SorReview) =>
    apiFetch<Sor>(`/orders/sor/${id}/review`, { method: 'POST', body }),
  recordDelivery: (id: string, body: DeliveryCreate) =>
    apiFetch<Sor>(`/orders/sor/${id}/deliveries`, { method: 'POST', body }),
  history: (recordId: string) => apiFetch<OrderHistoryRow[]>(`/orders/${recordId}/history`),
}
