import type { Enquiry } from '../api/types'

export const CLOSED_ENQUIRY_STATUSES: readonly string[] = ['Lost', 'Won', 'Expired']

export const isClosed = (e: Pick<Enquiry, 'status'>) => CLOSED_ENQUIRY_STATUSES.includes(e.status)

/** The central queue (PRD §6): open enquiries with no owner. */
export const isUnassigned = (e: Enquiry) => !e.assigned_to_user_id && !isClosed(e)

/** Human labels for status-history `source` values (DD-001 / DD-002). */
export const STATUS_SOURCE_LABELS: Record<string, string> = {
  enquiry_created: 'Enquiry created',
  manual: 'Manual change',
  marked_lost: 'Marked lost',
  reopened: 'Reopened',
  quotation_created: 'Quotation created',
  quotation_sent: 'Quotation sent',
  quotation_won: 'Customer accepted quotation',
  purchase_document_registered: 'PO/WO registered',
  sor_created: 'SOR submitted',
  sor_approved: 'SOR approved by store',
  sor_rejected: 'SOR rejected by store',
}
