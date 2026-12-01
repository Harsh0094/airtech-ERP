// Response and request shapes mirroring the backend schemas and service dicts.
// Decimal columns arrive as JSON numbers from SQL rows, but as strings inside
// JSONB payloads (SOR items and deliveries), so numeric fields accept both.
import type {
  ActivityType,
  EnquiryCategory,
  EnquiryStatus,
  EnquiryType,
  PurchaseDocumentType,
  QuotationCategory,
  QuotationStatus,
  Role,
  SentChannel,
  TaxType,
} from './constants'

export type Num = number | string
export type ISODateTime = string
export type ISODate = string

// ---- Auth -----------------------------------------------------------------
export interface LoginRequest {
  email: string
  password: string
}
export interface TokenResponse {
  access_token: string
  token_type: string
}
export interface User {
  user_id: string
  name: string
  email: string
  role: Role
}

// ---- Enquiries -------------------------------------------------------------
export interface Enquiry {
  enquiry_id: string
  enquiry_number: string
  customer_id: string | null
  customer_name: string
  company_name: string | null
  contact_person: string | null
  email: string | null
  phone: string
  landline_number: string | null
  meeting_with: string[] | null
  address: string | null
  site_name: string | null
  site_address: string | null
  enquiry_type: EnquiryType
  enquiry_category: EnquiryCategory
  requirement: string
  source: string | null
  assigned_to_user_id: string | null
  assigned_to_name: string | null
  created_by_user_id: string | null
  created_by_name: string | null
  status: EnquiryStatus
  next_follow_up_at: ISODateTime | null
  remarks: string | null
  lost_reason: string | null
  lost_reason_details: string | null
  lost_at: ISODateTime | null
  won_at: ISODateTime | null
  created_at: ISODateTime
  updated_at: ISODateTime | null
}

export interface EnquiryCreate {
  customer_name: string
  phone: string
  enquiry_type: EnquiryType
  enquiry_category: EnquiryCategory
  requirement: string
  company_name?: string
  contact_person?: string
  email?: string
  landline_number?: string
  address?: string
  site_name?: string
  site_address?: string
  source?: string
  remarks?: string
  next_follow_up_at?: ISODateTime
}

export interface StatusHistoryRow {
  previous_status: string | null
  new_status: string
  changed_by_user_id: string | null
  changed_at: ISODateTime
  reason: string | null
  source: string | null
}

export interface AssignmentHistoryRow {
  previous_owner_id: string | null
  new_owner_id: string | null
  assigned_by_user_id: string | null
  assigned_at: ISODateTime
}

// ---- Activities (follow-ups, meetings, site visits) -----------------------
export interface ActivityCompletion {
  outcome: string
  remarks?: string | null
  next_follow_up_at?: ISODateTime | null
  completed_at?: ISODateTime
  actor_id?: string
}

export interface Activity {
  activity_id: string
  enquiry_id: string
  activity_type: ActivityType
  title: string
  status: 'Scheduled' | 'Completed' | 'Cancelled'
  owner_id: string
  created_by: string
  starts_at: ISODateTime
  ends_at: ISODateTime | null
  created_at: ISODateTime
  updated_at: ISODateTime
  details: {
    notes?: string | null
    location?: string | null
    participants?: string[]
    completion_history?: ActivityCompletion[]
    [key: string]: unknown
  } | null
}

export interface ActivityCreate {
  enquiry_id: string
  activity_type: ActivityType
  title: string
  starts_at: ISODateTime
  ends_at?: ISODateTime
  notes?: string
  location?: string
}

export interface ActivityComplete {
  outcome: string
  remarks?: string
  next_follow_up_at?: ISODateTime
}

// ---- Quotations ------------------------------------------------------------
export interface QuotationItemIn {
  description: string
  product_code?: string | null
  quantity: Num
  unit?: string
  rate: Num
  duration?: Num
  position?: number
}

export interface QuotationItem extends QuotationItemIn {
  item_id: string
  quotation_id: string
  unit: string
  duration: Num
  line_total: Num
  position: number
}

export interface ApprovalHistoryEntry {
  decision?: string
  comments?: string | null
  actor_id?: string
  at?: ISODateTime
  [key: string]: unknown
}

export interface Quotation {
  quotation_id: string
  quotation_number: string
  enquiry_id: string
  customer_name: string | null
  company_name: string | null
  category: QuotationCategory
  quotation_date: ISODate | null
  valid_until: ISODate | null
  subject: string
  requirement: string | null
  revision_number: number | null
  status: QuotationStatus
  approval_status: 'Not Submitted' | 'Pending' | 'Not Required' | 'Approved' | 'Rejected' | null
  approval_history: ApprovalHistoryEntry[] | null
  validity_days: number
  tax_percent: Num
  tax_type: TaxType
  freight: Num
  security_deposit: Num
  subtotal: Num
  taxable_amount: Num
  tax_amount: Num
  total_amount: Num
  recipient: string | null
  channel: SentChannel | null
  sent_at: ISODateTime | null
  created_by_name: string | null
  created_at: ISODateTime
  items: QuotationItem[]
  terms: string[]
  scope_clauses: string[]
}

export interface QuotationCreate {
  enquiry_id: string
  category: QuotationCategory
  subject: string
  requirement?: string
  validity_days: number
  tax_percent: number
  tax_type: TaxType
  freight: number
  security_deposit: number
  terms: string[]
  scope_clauses: string[]
  items: QuotationItemIn[]
}

export interface QuotationHistoryRow {
  history_id: string
  previous_status: string | null
  new_status: string
  changed_by_user_id: string | null
  changed_by_name: string | null
  note: string | null
  changed_at: ISODateTime
}

export interface SentConfirmation {
  recipient: string
  channel: SentChannel
  notes?: string
}

// ---- Orders: PO/WO, SOR, deliveries ---------------------------------------
export interface OrderRecord<P> {
  record_id: string
  record_type: 'purchase_document' | 'sor' | 'change_request'
  status: string
  parent_id: string | null
  created_by: string
  created_at: ISODateTime
  updated_at: ISODateTime
  payload: P
}

export interface PurchaseDocumentPayload {
  enquiry_id: string
  quotation_id: string | null
  customer_id: string | null
  document_type: PurchaseDocumentType
  document_number: string
  document_date: ISODate | null
  amount: Num | null
  notes: string | null
}

export interface PurchaseDocumentCreate {
  enquiry_id: string
  quotation_id?: string
  document_type: PurchaseDocumentType
  document_number: string
  document_date?: ISODate
  amount?: string
  notes?: string
}

export interface SorItemIn {
  description: string
  product_code?: string | null
  quantity: Num
  unit?: string
  rate: Num
}

export interface SorItem extends SorItemIn {
  item_id: string
  unit: string
}

export interface SorReviewEntry {
  decision: 'Approved' | 'Rejected'
  rejection_category: string | null
  remarks: string | null
  affected_items: string[]
  actor_id: string
  at: ISODateTime
}

export interface DeliveryEntry {
  delivery_id: string
  delivered_at: ISODate
  quantities: Record<string, Num>
  remarks: string | null
  actor_id: string
  created_at: ISODateTime
}

export interface SorPayload {
  enquiry_id: string
  purchase_document_id: string
  quotation_id: string
  previous_sor_id: string | null
  notes: string | null
  items: SorItem[]
  sor_number: string
  review_history: SorReviewEntry[]
  deliveries: DeliveryEntry[]
  order_status?: string
}

export type PurchaseDocument = OrderRecord<PurchaseDocumentPayload>
export type Sor = OrderRecord<SorPayload>

export interface SorCreate {
  enquiry_id: string
  purchase_document_id: string
  quotation_id: string
  previous_sor_id?: string
  notes?: string
  items: SorItemIn[]
}

export interface SorReview {
  decision: 'Approved' | 'Rejected'
  rejection_category?: string
  remarks?: string
  affected_items?: string[]
}

export interface DeliveryCreate {
  delivered_at: ISODate
  quantities: Record<string, string>
  remarks?: string
}

export interface OrderHistoryRow {
  action: string
  actor_id: string | null
  occurred_at: ISODateTime
  before_data: unknown
  after_data: unknown
  reason: string | null
}
