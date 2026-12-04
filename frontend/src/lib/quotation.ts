import type { Quotation, SorItemIn } from '../api/types'

/**
 * F7: the status shown for a quotation. Approval does not change `status` (it stays
 * "Pending Approval" until the quotation is sent, DD-004), so an approved or
 * approval-free quotation is shown as "Ready to send" (DD-017). Generating the Outlook
 * draft does not change it: only "Mark as sent" does.
 */
export function quotationStatusLabel(q: Pick<Quotation, 'status' | 'approval_status'>) {
  if (q.status === 'Pending Approval' && (q.approval_status === 'Approved' || q.approval_status === 'Not Required'))
    return 'Ready to send'
  return q.status
}

/** True when this user submitted the quotation and so may not approve it (DD-008). */
export function isOwnSubmission(q: Pick<Quotation, 'submitted_by_user_id'>, userId: string | undefined) {
  return !!userId && q.submitted_by_user_id === userId
}

/** Only a Draft that is the latest revision can be edited (DD-004, F19). Anything else needs a revision. */
export const isEditable = (q: Pick<Quotation, 'status' | 'is_latest_revision'>) =>
  q.status === 'Draft' && q.is_latest_revision !== false

/** DD-014: SOR lines from the won quotation: every part's items, labelled with their part when there are several. */
export function sorItemsFromQuotation(quotation: Pick<Quotation, 'items' | 'parts'>): SorItemIn[] {
  const parts = quotation.parts ?? []
  // DD-015 (6c): a blank rate only exists on a Draft; it is 0 here, as in the totals.
  if (parts.length <= 1) return quotation.items.map((i) => ({ ...i, rate: i.rate ?? 0, part: null }))
  return parts.flatMap((p) =>
    [...p.items]
      .sort((a, b) => a.position - b.position)
      .map((i) => ({ ...i, rate: i.rate ?? 0, part: `Part ${p.letter}` })),
  )
}
