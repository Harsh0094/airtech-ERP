// Allowed values copied from the backend Pydantic `Literal`s. The backend has no
// options endpoint, so keep these in sync with:
//   backend/app/modules/auth/schemas.py           (UserRole)
//   backend/app/modules/enquiries/schemas.py      (EnquiryType, EnquiryCategory, EnquiryStatus)
//   backend/app/modules/activities/schemas.py     (activity_type)
//   backend/app/modules/quotations/schemas.py     (QuotationCategory, QuotationStatus, channel, tax_type)
//   backend/app/modules/sales_orders/schemas.py   (document_type, SOR review decision)
//   backend/app/modules/enquiries/schemas.py      (LostReason)
//   backend/app/modules/quotations/schemas.py     (CustomerOutcome)

export const ROLES = [
  'Admin',
  'Sales',
  'Sales Manager',
  'SDE',
  'Order / Store',
  'Store Team',
  'Accounts',
  'Store Manager',
] as const
export type Role = (typeof ROLES)[number]

export const ENQUIRY_TYPES = [
  'New Client',
  'Existing Client - Repeat Order',
  'Maintenance Renewal',
  'Service Query',
] as const
export type EnquiryType = (typeof ENQUIRY_TYPES)[number]

export const ENQUIRY_CATEGORIES = ['Outright Sale', 'Rental', 'Airtime/Frequency', 'CAMC', 'NAMC'] as const
export type EnquiryCategory = (typeof ENQUIRY_CATEGORIES)[number]

// Note the en dash (U+2013) in "Order Rejected – Sales Follow-up".
export const ENQUIRY_STATUSES = [
  'New',
  'Quotation in Progress',
  'Quotation Sent',
  'Follow-up',
  'Customer Confirmed',
  'PO Sent',
  'On Hold',
  'Lost',
  'Won',
  'Order Requested',
  'Order Rejected – Sales Follow-up',
  'Expired',
] as const
export type EnquiryStatus = (typeof ENQUIRY_STATUSES)[number]

export const ACTIVITY_TYPES = ['Follow-up', 'Meeting', 'Site Visit'] as const
export type ActivityType = (typeof ACTIVITY_TYPES)[number]

// DD-016 rule 7: 'Accessories (Outright)' is a quotation part type only (not an enquiry category).
export const QUOTATION_CATEGORIES = ['Outright Sale', 'Airtime/Frequency', 'Rental', 'CAMC', 'NAMC', 'Accessories (Outright)'] as const
export type QuotationCategory = (typeof QUOTATION_CATEGORIES)[number]

// DD-011: quotation_term_options.term_type (backend quotation_terms/schemas.py TermType).
export const TERM_TYPES = ['Payment', 'Billing'] as const
export type TermType = (typeof TERM_TYPES)[number]

/** Sale type -> master clause applicability flag (backend quotation_terms/engine.py CATEGORY_FIELDS). */
export const TERM_APPLICABILITY = [
  { category: 'Outright Sale', field: 'applicable_outright_sale' },
  { category: 'Airtime/Frequency', field: 'applicable_airtime_frequency' },
  { category: 'Rental', field: 'applicable_rental' },
  { category: 'CAMC', field: 'applicable_camc' },
  { category: 'NAMC', field: 'applicable_namc' },
  { category: 'Accessories (Outright)', field: 'applicable_accessories' },
] as const

export const QUOTATION_STATUSES = [
  'Draft',
  'Pending Approval',
  'Sent',
  'Under Negotiation',
  'Won',
  'Lost',
  'Expired',
  'Superseded',
  'Cancelled',
] as const
export type QuotationStatus = (typeof QUOTATION_STATUSES)[number]

// DD-018: GST prints one "GST@18%" row (default); CGST/SGST the two halves; IGST one row.
// DD-019: a Rental line is quoted per day or per month (backend quotations/schemas.py DurationUnit).
export const DURATION_UNITS = ['month', 'day'] as const
export type DurationUnit = (typeof DURATION_UNITS)[number]

// DD-021: a Rental part's security deposit: computed ("auto") or none.
export const DEPOSIT_MODES = ['auto', 'none'] as const
export type DepositMode = (typeof DEPOSIT_MODES)[number]

export const TAX_TYPES = ['GST', 'CGST/SGST', 'IGST'] as const
export const TAX_TYPE_LABELS: Record<(typeof TAX_TYPES)[number], string> = {
  GST: 'GST (one row)',
  'CGST/SGST': 'CGST + SGST',
  IGST: 'IGST',
}

/** Units offered on a quotation line (free text is still allowed). Printed as "01 No.", "300 Mtrs." (DD-014). */
export const UNITS = ['Nos', 'Mtrs', 'Sets', 'Lot'] as const
export type TaxType = (typeof TAX_TYPES)[number]

// Customer responses to a sent quotation (POST /quotations/{id}/customer-response, DD-009).
export const CUSTOMER_OUTCOMES = ['Won', 'Negotiation', 'Revision Requested', 'Lost'] as const
export type CustomerOutcome = (typeof CUSTOMER_OUTCOMES)[number]

export const LOST_REASONS = [
  'Price Too High',
  'Competitor Selected',
  'Customer Cancelled Requirement',
  'Budget Not Available',
  'Requirement Postponed',
  'Technical Mismatch',
  'Customer Not Responding',
  'Delivery Timeline Issue',
  'Duplicate Enquiry',
  'Other',
] as const
export type LostReason = (typeof LOST_REASONS)[number]

export const SENT_CHANNELS = ['Email', 'WhatsApp', 'Hand Delivery', 'Other'] as const
export type SentChannel = (typeof SENT_CHANNELS)[number]

export const PURCHASE_DOCUMENT_TYPES = ['PO', 'WO'] as const
export type PurchaseDocumentType = (typeof PURCHASE_DOCUMENT_TYPES)[number]

export const SOR_STATUSES = ['Pending Review', 'Approved', 'Rejected', 'Partially Delivered', 'Delivered'] as const
export type SorStatus = (typeof SOR_STATUSES)[number]

// Enquiry statuses from which a PO/WO and SOR may follow (DD-001 auto rules).
export const ORDER_STAGE_STATUSES: readonly string[] = [
  'Customer Confirmed',
  'PO Sent',
  'Order Requested',
  'Order Rejected – Sales Follow-up',
  'Won',
]

/** DD-015: AccessoryType in backend app/modules/accessories/schemas.py. */
export const ACCESSORY_TYPES = [
  'Battery',
  'Charger',
  'Antenna',
  'Belt Clip',
  'Carrying Case',
  'Earpiece/Headset',
  'Cable',
  'Connector',
  'Power Supply',
  'Installation',
  'Other',
] as const
export type AccessoryType = (typeof ACCESSORY_TYPES)[number]

/** DD-015: AccessoryUnit (accessories are counted in Nos or sold per metre). */
export const ACCESSORY_UNITS = ['Nos', 'Mtrs'] as const
