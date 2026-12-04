import { apiFetch } from './client'
import type { DepositMode, QuotationStatus } from './constants'
import type {
  AttendeeOption,
  CustomerResponseRequest,
  EmailDraftDefaults,
  EmailSentConfirmation,
  OutlookDraftRequest,
  CustomerResponseResult,
  Quotation,
  QuotationCreate,
  QuotationDraftUpdate,
  QuotationHistoryRow,
  ScopePreview,
  ScopePreviewRequest,
  SentConfirmation,
} from './types'

export const quotationsApi = {
  list: (query: { enquiry_id?: string; status?: QuotationStatus } = {}) =>
    apiFetch<Quotation[]>('/quotations/', { query }),
  get: (id: string) => apiFetch<Quotation>(`/quotations/${id}`),
  create: (body: QuotationCreate) => apiFetch<Quotation>('/quotations/', { method: 'POST', body }),
  /** DD-013: the default Scope of Work for the form (rental clauses, damage table filtered by the items). */
  scopePreview: (body: ScopePreviewRequest) =>
    apiFetch<ScopePreview>('/quotations/scope-preview', { method: 'POST', body }),
  /** DD-014: preset notes printed under a part, by sale type. */
  partNotePresets: () => apiFetch<Record<string, string[]>>('/quotations/part-note-presets'),
  /** Edit a Draft quotation (latest revision only). */
  update: (id: string, body: QuotationDraftUpdate) => apiFetch<Quotation>(`/quotations/${id}`, { method: 'PATCH', body }),
  /** Submit for approval ("Pending Approval"). Customer outcomes go through customerResponse. */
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
  /** DD-021: Admin-configured defaults of the quotation form. */
  formDefaults: () => apiFetch<{ rental_deposit_default: DepositMode }>('/quotations/form-defaults'),
  markSent: (id: string, body: SentConfirmation) =>
    apiFetch<Quotation>(`/quotations/${id}/sent`, { method: 'POST', body }),
  /** DD-017: "Did you send the email to the customer?" Yes: Sent, with the draft's recipients and attachments. */
  markEmailSent: (id: string, body: EmailSentConfirmation = {}) =>
    apiFetch<Quotation>(`/quotations/${id}/mark-email-sent`, { method: 'POST', body }),
  /** Won, Negotiation, Revision Requested or Lost (DD-009). */
  customerResponse: (id: string, body: CustomerResponseRequest) =>
    apiFetch<CustomerResponseResult>(`/quotations/${id}/customer-response`, { method: 'POST', body }),
  history: (id: string) => apiFetch<QuotationHistoryRow[]>(`/quotations/${id}/history`),
  pdf: (id: string) => apiFetch<Response>(`/quotations/${id}/pdf`, { raw: true }),
  /** DD-012: the generated letter body for an enquiry, attendees and requirement. */
  /** 6d: part_count > 1 leaves out "We have pleasure …"; default_attendee_id is the sender (never an Admin). */
  bodyPreview: (body: {
    enquiry_id: string
    attendees: string[]
    requirement?: string | null
    subject?: string
    part_count?: number
  }) => apiFetch<{ body_text: string; default_attendee_id: string | null }>('/quotations/body-preview', { method: 'POST', body }),
  /** DD-012: active users (id and name) for the attendee picker. */
  attendeeOptions: () => apiFetch<AttendeeOption[]>('/quotations/attendee-options'),
  /** DD-012: defaults of the Send quotation form. */
  emailDraft: (id: string) => apiFetch<EmailDraftDefaults>(`/quotations/${id}/email-draft`),
  /** DD-012: returns the .eml draft (raw Response). DD-017: not a send; use markEmailSent after sending it. */
  outlookDraft: (id: string, body: OutlookDraftRequest) =>
    apiFetch<Response>(`/quotations/${id}/outlook-draft`, { method: 'POST', body, raw: true }),
}
