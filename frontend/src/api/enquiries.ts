import { apiFetch } from './client'
import type { AssignmentHistoryRow, Enquiry, EnquiryCreate, StatusHistoryRow } from './types'

export const enquiriesApi = {
  list: () => apiFetch<Enquiry[]>('/enquiries/'),
  get: (id: string) => apiFetch<Enquiry>(`/enquiries/${id}`),
  create: (body: EnquiryCreate) => apiFetch<Enquiry>('/enquiries/', { method: 'POST', body }),
  assign: (id: string, assignedToUserId: string) =>
    apiFetch<Enquiry>(`/enquiries/${id}/assign`, {
      method: 'PATCH',
      body: { assigned_to_user_id: assignedToUserId },
    }),
  statusHistory: (id: string) => apiFetch<StatusHistoryRow[]>(`/enquiries/${id}/status-history`),
  assignmentHistory: (id: string) => apiFetch<AssignmentHistoryRow[]>(`/enquiries/${id}/assignment-history`),
}
