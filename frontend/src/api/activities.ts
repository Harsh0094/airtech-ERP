import { apiFetch } from './client'
import type { Activity, ActivityComplete, ActivityCreate } from './types'

export const activitiesApi = {
  listForEnquiry: (enquiryId: string) =>
    apiFetch<Activity[]>('/activities/', { query: { enquiry_id: enquiryId } }),
  create: (body: ActivityCreate) => apiFetch<Activity>('/activities/', { method: 'POST', body }),
  complete: (id: string, body: ActivityComplete) =>
    apiFetch<Activity>(`/activities/${id}/complete`, { method: 'POST', body }),
}
