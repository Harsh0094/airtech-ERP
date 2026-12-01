import { apiFetch } from './client'
import type { QuotationStatus } from './constants'
import type { Quotation, QuotationCreate, QuotationHistoryRow, SentConfirmation } from './types'

export const quotationsApi = {
  list: (query: { enquiry_id?: string; status?: QuotationStatus } = {}) =>
    apiFetch<Quotation[]>('/quotations/', { query }),
  get: (id: string) => apiFetch<Quotation>(`/quotations/${id}`),
  create: (body: QuotationCreate) => apiFetch<Quotation>('/quotations/', { method: 'POST', body }),
  /** Submit for approval ("Pending Approval") or record the customer outcome ("Won"). */
  setStatus: (id: string, status: QuotationStatus, notes?: string) =>
    apiFetch<Quotation>(`/quotations/${id}/status`, {
      method: 'POST',
      body: { status, notes: notes || undefined },
    }),
  decide: (id: string, decision: 'Approved' | 'Rejected', comments?: string) =>
    apiFetch<Quotation>(`/quotations/${id}/approval`, {
      method: 'POST',
      body: { decision, comments: comments || undefined },
    }),
  markSent: (id: string, body: SentConfirmation) =>
    apiFetch<Quotation>(`/quotations/${id}/sent`, { method: 'POST', body }),
  history: (id: string) => apiFetch<QuotationHistoryRow[]>(`/quotations/${id}/history`),
  pdf: (id: string) => apiFetch<Response>(`/quotations/${id}/pdf`, { raw: true }),
}
