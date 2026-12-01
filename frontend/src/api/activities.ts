import { apiFetch } from './client'
import type { Activity, ActivityComplete, ActivityCreate, FollowUpOutcomes } from './types'

export const activitiesApi = {
  listForEnquiry: (enquiryId: string) =>
    apiFetch<Activity[]>('/activities/', { query: { enquiry_id: enquiryId } }),
  create: (body: ActivityCreate) => apiFetch<Activity>('/activities/', { method: 'POST', body }),
  /** Configured follow-up outcomes, each with a suggested next follow-up (DD-006). */
  outcomes: () => apiFetch<FollowUpOutcomes>('/activities/follow-up-outcomes'),
  complete: (id: string, body: ActivityComplete) =>
    apiFetch<Activity>(`/activities/${id}/complete`, { method: 'POST', body }),
}
