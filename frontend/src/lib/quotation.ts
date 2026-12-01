import type { Quotation } from '../api/types'

/**
 * F7: the status shown for a quotation. Approval does not change `status` (it stays
 * "Pending Approval" until the quotation is sent, DD-004), so an approved or
 * approval-free quotation is shown as ready to send.
 */
export function quotationStatusLabel(q: Pick<Quotation, 'status' | 'approval_status'>) {
  if (q.status === 'Pending Approval' && (q.approval_status === 'Approved' || q.approval_status === 'Not Required'))
    return 'Approved – ready to send'
  return q.status
}

/** True when this user submitted the quotation and so may not approve it (DD-008). */
export function isOwnSubmission(q: Pick<Quotation, 'submitted_by_user_id'>, userId: string | undefined) {
  return !!userId && q.submitted_by_user_id === userId
}

/** Only a Draft that is the latest revision can be edited (DD-004, F19). Anything else needs a revision. */
export const isEditable = (q: Pick<Quotation, 'status' | 'is_latest_revision'>) =>
  q.status === 'Draft' && q.is_latest_revision !== false
