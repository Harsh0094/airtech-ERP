// Response and request shapes mirroring the backend schemas and service dicts.
// Decimal columns arrive as JSON numbers from SQL rows, but as strings inside
// JSONB payloads (SOR items and deliveries), so numeric fields accept both.
import type {
  ActivityType,
  CustomerOutcome,
  EnquiryCategory,
  EnquiryStatus,
  EnquiryType,
  LostReason,
  PurchaseDocumentType,
  QuotationCategory,
  QuotationStatus,
  Role,
  SentChannel,
  TaxType,
  DurationUnit,
  DepositMode,
  TermType,
  AccessoryType,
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
  /** DD-014: printed in the quotation closing block and the email signature. */
  mobile?: string | null
  tel?: string | null
}

/** PATCH /auth/me and /auth/users/{id}. A blank value clears the number. */
export interface UserContactUpdate {
  mobile?: string | null
  tel?: string | null
}

// ---- Enquiries -------------------------------------------------------------
export interface Enquiry {
  enquiry_id: string
  enquiry_number: string
  customer_id: string | null
  /** Labelled "Company name" (DD-016), printed after M/s. */
  customer_name: string
  /** Legacy company field, set only on enquiries saved before DD-016. */
  company_name: string | null
  contact_person: string | null
  contact_designation: string | null
  email: string | null
  /** Null on rows saved before DD-016, whose phone is free text. */
  phone_country_code: string | null
  phone: string | null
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
  email: string
  enquiry_type: EnquiryType
  enquiry_category: EnquiryCategory
  requirement: string
  /** Mobile or landline: at least one is required (DD-016). */
  phone?: string
  phone_country_code?: string
  landline_number?: string
  company_name?: string
  contact_person?: string
  contact_designation?: string
  address?: string
  site_name?: string
  site_address?: string
  source?: string
  remarks?: string
  next_follow_up_at?: ISODateTime
}

// History rows carry the actor's name next to each id (F2). The name is null when the id is.
export interface StatusHistoryRow {
  previous_status: string | null
  new_status: string
  changed_by_user_id: string | null
  changed_by_name?: string | null
  changed_at: ISODateTime
  reason: string | null
  source: string | null
}

export interface AssignmentHistoryRow {
  previous_owner_id: string | null
  new_owner_id: string | null
  assigned_by_user_id: string | null
  previous_owner_name?: string | null
  new_owner_name?: string | null
  assigned_by_name?: string | null
  assigned_at: ISODateTime
}

// ---- Activities (follow-ups, meetings, site visits) -----------------------
export interface ActivityCompletion {
  outcome: string
  remarks?: string | null
  next_follow_up_at?: ISODateTime | null
  completed_at?: ISODateTime
  actor_id?: string
  actor_name?: string | null
  next_activity_id?: string
}

/** GET /activities/follow-up-outcomes (DD-006). */
export interface FollowUpOutcome {
  label: string
  next_in_working_days: number | null
  requires_next_follow_up: boolean
  suggested_next_at: ISODateTime | null
}

export interface FollowUpOutcomes {
  outcomes: FollowUpOutcome[]
  allow_custom: boolean
  time_of_day: string
  timezone: string
  working_days: number[]
}

export interface Activity {
  activity_id: string
  enquiry_id: string
  activity_type: ActivityType
  title: string
  status: 'Scheduled' | 'Completed' | 'Cancelled'
  owner_id: string
  owner_name?: string | null
  created_by: string
  created_by_name?: string | null
  starts_at: ISODateTime
  ends_at: ISODateTime | null
  created_at: ISODateTime
  updated_at: ISODateTime
  details: {
    notes?: string | null
    location?: string | null
    participants?: string[]
    completion_history?: ActivityCompletion[]
    quotation_id?: string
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
/** DD-015 (6c): one accessory included in a radio line, printed in "along with …". A snapshot. */
export interface QuotationInclusion {
  slot_type: string | null
  label: string | null
  inclusion_label: string | null
  product_id: string | null
  product_code: string | null
  name: string | null
  qty: number
  /** default = the slot's default, swapped = another compatible option, extra = an Included extra. */
  source: 'default' | 'swapped' | 'extra'
}

/** The values a line had when the form filled it, for the "changed" tag. */
export interface LineDefaults {
  description?: string
  quantity?: Num
  unit?: string
  rate?: Num | null
  hsn_code?: string | null
  sac_code?: string | null
  remark?: string | null
  inclusions?: QuotationInclusion[]
}

/** DD-015 (6c): where a line came from (standard set, kit or extra) and its default values. */
export interface LineOrigin {
  source: 'standard' | 'kit' | 'extra'
  kit_id?: string | null
  kit_item_id?: string | null
  link_key?: string | null
  /** Kit lines: the main-line units the quantities were expanded for, and the kit's name. */
  units?: number | null
  kit_name?: string | null
  default: LineDefaults
}

export interface QuotationItemIn {
  description: string
  /** Link to the product master (Phase 2); null for free-text lines. */
  product_id?: string | null
  product_code?: string | null
  quantity: Num
  unit?: string
  /** DD-015 (6c): null = blank. Counts as 0; Submit for approval is refused until it is filled. */
  rate: Num | null
  rate_unit?: string | null
  duration?: Num
  /** DD-019: Rental lines: 'day' or 'month'. Null on older lines = month. */
  duration_unit?: DurationUnit | null
  /** DD-019: printed under the description as a yellow "Note:". */
  note?: string | null
  position?: number
  /** DD-014: group within the part (1a, 1b, 2a … numbering when a part has several groups). */
  group_no?: number
  hsn_code?: string | null
  sac_code?: string | null
  remark?: string | null
  locations_title?: string | null
  locations?: string[]
  /** DD-015 (6c): included accessories, origin snapshot and the key tying kit / extra lines to their main line. */
  inclusions?: QuotationInclusion[]
  origin?: LineOrigin | null
  link_key?: string | null
}

export interface QuotationItem extends QuotationItemIn {
  item_id: string
  quotation_id: string
  unit: string
  duration: Num
  line_total: Num
  position: number
  part_id?: string | null
  /** DD-014: the part's letter and the printed Sr. No. ("1a.", "01."). */
  part_letter?: string
  sr?: string
  /** DD-015 (6c): true when the line differs from its origin snapshot; the fields that differ. */
  changed?: boolean
  changed_fields?: string[]
  /** DD-017 (BUG-04): read-only, from the linked product. Null on free-text lines. */
  category_id?: string | null
  category_name?: string | null
  /** "along with Li-on Battery, …", empty without inclusions. */
  inclusions_text?: string
  /** 6d: security deposit per unit snapshot (Rental parts); null elsewhere. */
  deposit_per_unit?: Num | null
}

/** DD-014: a group of items within a part. The title is shown in the form only. */
export interface QuotationGroup {
  group_no: number
  title: string | null
}

/** DD-014: one part (Part A, Part B, …) of a saved quotation. */
export interface QuotationPart {
  part_id: string
  position: number
  letter: string
  category: QuotationCategory
  title: string | null
  /** Print GST rows and Grand Total under the part. */
  show_tax: boolean
  note: string | null
  /** DD-019: the unit new Rental lines of the part start with. Null = month. */
  duration_unit?: DurationUnit | null
  groups: QuotationGroup[]
  tax_percent: Num
  freight: Num
  security_deposit: Num
  subtotal: Num
  taxable_amount: Num
  tax_amount: Num
  total_basic_amount: Num
  total_amount: Num
  terms: string[]
  payment_terms: string | null
  billing_terms: string | null
  master_terms_snapshot: TermsSnapshot | null
  scope_clauses: ScopeClause[]
  scope_subtitle: string | null
  items: QuotationItem[]
  item_numbers: string[]
  /** 6d: Rental parts: Σ qty × deposit per unit, whether Sales overrode it, and the "changed" tag. */
  deposit_computed?: Num | null
  deposit_overridden?: boolean
  deposit_changed?: boolean
  /** DD-021: Rental parts: computed ("auto") or no deposit ("none"). Null (older parts) = auto. */
  deposit_mode?: DepositMode | null
}

/** DD-014: a part sent on create / draft edit (backend QuotationPartIn). */
export interface QuotationPartIn {
  /** A stored part's id keeps its terms / scope snapshot when those are omitted. */
  part_id?: string | null
  category: QuotationCategory
  title?: string | null
  show_tax?: boolean | null
  note?: string | null
  duration_unit?: DurationUnit | null
  groups?: QuotationGroup[]
  tax_percent: number
  freight: number
  /** 6d: a Rental part's deposit is computed by the server unless deposit_overridden is true. */
  security_deposit?: number | null
  deposit_overridden?: boolean | null
  deposit_mode?: DepositMode | null
  terms?: string[]
  payment_terms?: string | null
  billing_terms?: string | null
  scope_clauses?: ScopeClause[]
  items: QuotationItemIn[]
}

export interface ApprovalHistoryEntry {
  decision?: string
  comments?: string | null
  actor_id?: string
  actor_name?: string | null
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
  is_latest_revision: boolean | null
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
  send_notes: string | null
  /** DD-016 rule 8: how the PDFs were attached on the last Outlook draft; null for other channels. */
  send_pdf_mode?: PdfMode | null
  follow_up_at: ISODateTime | null
  /** Earliest still-scheduled follow-up for this quotation (F18), null when none. */
  next_follow_up_at: ISODateTime | null
  revision_reason: string | null
  submitted_by_user_id: string | null
  submitted_by_name: string | null
  created_by_name: string | null
  created_at: ISODateTime
  items: QuotationItem[]
  terms: string[]
  /** DD-011: the chosen Payment / Billing presets (quotation header). */
  payment_terms: string | null
  billing_terms: string | null
  /** DD-011: the saved terms as numbered lines. Never changes when the master changes. */
  master_terms_snapshot: TermsSnapshot | null
  /** DD-013: the saved Scope of Work snapshot. Never regenerated from the defaults. */
  scope_clauses: ScopeClause[]
  /** DD-013: "RENTAL EQUIPMENT" for Rental, the category otherwise. Null on older quotations. */
  scope_subtitle: string | null
  /** DD-012: Airtech users who met the customer (user ids) and their names. */
  attendees: string[]
  attendee_names: string[]
  /** DD-020: last server save; a local draft older than this warns before restoring. */
  updated_at?: ISODateTime | null
  /** DD-017: the Outlook draft waiting for "Mark as sent", or null. */
  outlook_draft?: PendingOutlookDraft | null
  /** DD-012: the letter body printed above the items. Null on quotations made before Phase 4. */
  body_text: string | null
  /** DD-014: Part A, Part B, … The header mirrors Part A and sums the totals. */
  parts?: QuotationPart[]
  total_basic_amount?: Num
  /** DD-014: closing-block signature snapshot. */
  sender_name?: string | null
  sender_mobile?: string | null
  sender_tel?: string | null
}

/** DD-013: one row of the rental damage-charge table. */
export interface DamageRow {
  sr?: number | null
  description: string
  rate: string
  equipment?: string | null
}

/** DD-013: one Scope of Work clause; the damage clause carries the damage-charge table. */
export interface ScopeClause {
  text: string
  damage_table?: DamageRow[]
  table_note?: string
}

/** POST /quotations/scope-preview (DD-013). */
export interface ScopePreviewRequest {
  enquiry_id: string
  category: QuotationCategory
  security_deposit: number
  items: { description: string | null; product_id: string | null; product_code: string | null }[]
}

export interface ScopePreview {
  subtitle: string
  clauses: ScopeClause[]
}

export interface TermsSnapshot {
  category?: string
  payment_terms?: string | null
  billing_terms?: string | null
  terms: { sequence: number; text: string; source: TermSource | 'custom' }[]
}

/**
 * POST /quotations. Send either `parts` (DD-014) or the flat single-part fields
 * (category, items, terms, freight, …), never both.
 */
export interface QuotationCreate {
  enquiry_id: string
  category?: QuotationCategory
  subject: string
  requirement?: string
  validity_days: number
  tax_percent?: number
  tax_type: TaxType
  freight?: number
  security_deposit?: number
  /** Omit to have the server generate them from the master (DD-011). */
  terms?: string[]
  payment_terms?: string | null
  billing_terms?: string | null
  /** Omit to have the server generate the default scope (DD-013). */
  scope_clauses?: ScopeClause[]
  attendees?: string[]
  /** Omit to have the server generate it from the attendees (DD-012). */
  body_text?: string | null
  items?: QuotationItemIn[]
  parts?: QuotationPartIn[]
}

/**
 * PATCH /quotations/{id}: Draft and latest revision only. Category cannot be changed.
 * Mirrors backend QuotationDraftUpdate (app/modules/quotations/schemas.py) field for field.
 * Changing validity_days also moves valid_until (quotation date + validity).
 */
export interface QuotationDraftUpdate {
  subject?: string
  requirement?: string | null
  validity_days?: number
  tax_percent?: number
  tax_type?: TaxType
  freight?: number
  security_deposit?: number
  terms?: string[]
  payment_terms?: string | null
  billing_terms?: string | null
  scope_clauses?: ScopeClause[]
  attendees?: string[]
  body_text?: string | null
  items?: QuotationItemIn[]
  /** DD-014: replaces every part and its items. Not together with the flat part fields. */
  parts?: QuotationPartIn[]
}

export interface QuotationHistoryRow {
  history_id: string
  previous_status: string | null
  new_status: string
  changed_by_user_id: string | null
  changed_by_name: string | null
  note: string | null
  /** F23: field-level old/new values of a draft edit. DD-016: on a Sent row, how the PDFs were attached. */
  changes: QuotationFieldChange[] | QuotationSentAs | OutlookDraftRecord | null
  changed_at: ISODateTime
}

/** DD-016 rule 8: one PDF with every part, or one PDF per part in the same email. */
export type PdfMode = 'combined' | 'per_part'

/** DD-016 rule 8: recorded on the Sent history row of an Outlook draft. */
export interface QuotationSentAs {
  pdf_mode: PdfMode
  attachments: string[]
}

export interface QuotationFieldChange {
  field: string
  old: unknown
  new: unknown
}

// ---- Quotation terms (DD-011) -------------------------------------------------------

export type TermSource = 'master' | 'payment' | 'billing'

export interface GeneratedTerm {
  name: string
  text: string
  source: TermSource
  sequence: number
}

export interface MasterTerm {
  term_id: string
  term_name: string
  term_text: string
  applicable_outright_sale: boolean
  applicable_airtime_frequency: boolean
  applicable_rental: boolean
  applicable_camc: boolean
  applicable_namc: boolean
  applicable_accessories: boolean
  display_order: number
  is_active: boolean
  updated_at: ISODateTime | null
}

export type MasterTermInput = Omit<MasterTerm, 'term_id' | 'is_active' | 'updated_at'>

export interface TermOption {
  option_id: string
  term_type: TermType
  term_value: string
  sort_order: number
  is_active: boolean
}

export type TermOptionInput = Pick<TermOption, 'term_type' | 'term_value' | 'sort_order'>

/** DD-016 rule 4: an Admin-managed starting subject for the quotation form. */
export interface SubjectTemplate {
  template_id: string
  subject_text: string
  /** Only sorts the dropdown: templates for the first part's sale type come first. */
  sale_type: QuotationCategory | null
  display_order: number
  is_active: boolean
}

export type SubjectTemplateInput = Pick<SubjectTemplate, 'subject_text' | 'sale_type' | 'display_order'>

/** DD-012: an Airtech user offered in the "Our attendee(s)" picker. */
export interface AttendeeOption {
  user_id: string
  name: string
}

/** DD-012: GET /quotations/{id}/email-draft, the defaults of the Send quotation form. */
export interface EmailDraftDefaults {
  to: string[]
  cc: string[]
  subject: string
  body: string
  attachment_name: string
  /** DD-016 rule 8: the send option is offered when there is more than one part. */
  part_count: number
  attachment_names: Record<PdfMode, string[]>
}

/** DD-017: the history row written when the Outlook draft is generated (status unchanged). */
export interface OutlookDraftRecord extends QuotationSentAs {
  kind: 'outlook_draft'
  to: string[]
  cc: string[]
  follow_up_at: ISODateTime | null
}

/** DD-017: Quotation.outlook_draft, the latest draft since the last status change. */
export interface PendingOutlookDraft {
  at: ISODateTime
  to: string[]
  cc: string[]
  follow_up_at: ISODateTime | null
  pdf_mode: PdfMode | null
  attachments: string[]
}

/** DD-017: POST /quotations/{id}/mark-email-sent. Recipients and attachments come from the draft. */
export interface EmailSentConfirmation {
  sent_at?: ISODateTime
  follow_up_at?: ISODateTime
  notes?: string
}

/** DD-012: POST /quotations/{id}/outlook-draft. Returns an .eml draft. DD-017: it does not mark the quotation Sent. */
export interface OutlookDraftRequest {
  to: string[]
  cc: string[]
  subject: string
  body: string
  follow_up_at?: ISODateTime
  pdf_mode?: PdfMode
}

export interface SentConfirmation {
  recipient: string
  channel: SentChannel
  follow_up_at?: ISODateTime
  notes?: string
}

export interface CustomerResponseRequest {
  outcome: CustomerOutcome
  notes?: string
  lost_reason?: LostReason
  lost_reason_details?: string
  revision_details?: string
  follow_up_at?: ISODateTime
}

export interface CustomerResponseResult {
  outcome: CustomerOutcome
  quotation: Quotation
  revision: Quotation | null
  enquiry_marked_lost: boolean
  follow_up_activity_id: string | null
}

// ---- Orders: PO/WO, SOR, deliveries ---------------------------------------
export interface OrderRecord<P> {
  record_id: string
  record_type: 'purchase_document' | 'sor' | 'change_request'
  status: string
  parent_id: string | null
  created_by: string
  created_by_name?: string | null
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
  amount_check?: AmountCheck
}

/** PO/WO amount compared with the quotation total (F12). Informational only. */
export interface AmountCheck {
  status: 'matched' | 'mismatch' | 'not_provided' | 'no_quotation'
  quotation_amount: string | null
  document_amount: string | null
  difference: string | null
  warning: string | null
}

/** Quotation totals copied into the SOR when it is created (F12). */
export interface QuotationTotals {
  quotation_number: string
  subtotal: string | null
  freight: string | null
  taxable_amount: string | null
  tax_percent: string | null
  tax_amount: string | null
  security_deposit: string | null
  total_amount: string | null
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
  /** DD-014: the quotation part the line came from, e.g. "Part B". */
  part?: string | null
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
  actor_name?: string | null
  at: ISODateTime
}

export interface DeliveryEntry {
  delivery_id: string
  delivered_at: ISODate
  quantities: Record<string, Num>
  remarks: string | null
  actor_id: string
  actor_name?: string | null
  created_at: ISODateTime
}

export interface SorPayload {
  enquiry_id: string
  purchase_document_id: string
  quotation_id: string
  previous_sor_id: string | null
  notes: string | null
  delivery_date?: ISODate | null
  delivery_address?: string | null
  payment_terms?: string | null
  quotation_totals?: QuotationTotals | null
  purchase_document_amount?: Num | null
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
  delivery_date: ISODate
  delivery_address: string
  payment_terms?: string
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
  actor_name?: string | null
  occurred_at: ISODateTime
  before_data: unknown
  after_data: unknown
  reason: string | null
}

// ---- Product master (DD-010) ---------------------------------------------------

export type RentalPeriodUnit = 'day' | 'week' | 'month' | 'year'

export interface Product {
  product_id: string
  category_id: string
  category: string | null
  product_code: string
  brand: string | null
  model_number: string | null
  name: string
  description: string | null
  unit: string | null
  sale_price: number | null
  rental_price: number | null
  /** DD-019: the price per day for Rental lines in Days. Null = missing, never calculated. */
  rental_price_daily?: number | null
  rental_price_daily_missing?: boolean
  rental_period_unit: RentalPeriodUnit | null
  gst_rate: number | null
  /** DD-014: HSN (goods) / SAC (services) code, copied onto quotation lines. */
  hsn_code?: string | null
  sac_code?: string | null
  /** DD-015: set on accessories only. */
  accessory_type?: AccessoryType | null
  inclusion_label?: string | null
  catalogue_ref?: string | null
  /** 6d: the product's own deposit per unit (null = category value), the category value and the one used. */
  deposit_per_unit?: number | null
  category_deposit_per_unit?: number | null
  deposit_amount?: number
  /** DD-021 (#18): own text, the category's, and the one the quotation form adds. */
  along_with_text?: string | null
  category_along_with_text?: string | null
  along_with?: string | null
  active: boolean
  sale_price_missing: boolean
  rental_price_missing: boolean
  created_at: ISODateTime | null
  updated_at: ISODateTime | null
}

export interface ProductPage {
  items: Product[]
  total: number
  page: number
  page_size: number
}

export interface ProductCategory {
  category_id: string
  name: string
  active: boolean
  /** 6d: security deposit per unit on Rental parts. */
  deposit_per_unit?: number
  /** DD-021 (#18): "along with ..." text added to a picked product's description. */
  along_with_text?: string | null
}

export interface ProductInput {
  category_id: string
  brand: string
  model_number: string
  name: string
  description: string | null
  unit: string
  sale_price: number | null
  rental_price: number | null
  /** DD-019: null = missing (never calculated from the monthly price). */
  along_with_text?: string | null
  rental_price_daily?: number | null
  rental_period_unit: RentalPeriodUnit
  gst_rate: number
  hsn_code: string | null
  sac_code: string | null
  /** 6d: blank = the category's deposit per unit. */
  deposit_per_unit?: number | null
}

export interface ProductImportRow {
  row: number
  status: 'create' | 'update' | 'error'
  brand: string | null
  model_number: string | null
  name: string | null
  errors: string[]
}

export interface ProductImportResult {
  dry_run: boolean
  saved: boolean
  summary: { create: number; update: number; error: number }
  rows: ProductImportRow[]
}

export interface ProductHistoryEntry {
  event_id: string
  action: string
  actor_id: string
  actor_name: string | null
  occurred_at: ISODateTime
  before_data: Record<string, unknown> | null
  after_data: Record<string, unknown>
}

// ---- Accessories, compatibility, standard sets and kits (DD-015) ----------------------

export interface AccessoryInput {
  code: string
  name: string
  accessory_type: AccessoryType
  brand: string
  unit: 'Nos' | 'Mtrs'
  sale_price: number | null
  rental_price: number | null
  hsn_code: string | null
  sac_code: string | null
  inclusion_label: string | null
  description: string | null
}

export interface AccessoryBrief {
  product_id: string
  product_code: string
  name: string
  accessory_type: AccessoryType | null
  inclusion_label: string | null
  unit: string | null
  sale_price: number | null
  rental_price: number | null
  hsn_code: string | null
  sac_code: string | null
  active: boolean
}

export interface Compatibility {
  model_product_id: string
  /** False when the model has no compatibility rows: everything of the type is offered, with a warning. */
  verified: boolean
  accessories: AccessoryBrief[]
}

export interface StandardSlotInput {
  slot_type: AccessoryType
  label: string
  default_accessory_id: string | null
  qty: number
}

export interface StandardSlot {
  slot_id: string
  position: number
  slot_type: AccessoryType
  label: string
  qty: number
  default_accessory: AccessoryBrief | null
}

export interface StandardSet {
  model_product_id: string
  slots: StandardSlot[]
  inclusions_text: string
}

export interface KitItemInput {
  product_id: string
  qty_per_unit: number
  unit: string | null
}

export interface KitInput {
  name: string
  applies_product_id: string | null
  applies_category_id: string | null
  target_sale_type: QuotationCategory
  part_title: string
  default_remark: string | null
  items: KitItemInput[]
}

export interface KitItem {
  kit_item_id: string
  product_id: string
  product_code: string | null
  name: string | null
  qty_per_unit: number
  unit: string
  position: number
  hsn_code: string | null
  sac_code: string | null
  sale_price: number | null
  rental_price: number | null
  active: boolean
}

export interface Kit {
  kit_id: string
  name: string
  applies_product_id: string | null
  applies_product: string | null
  applies_category_id: string | null
  applies_category: string | null
  target_sale_type: QuotationCategory
  part_title: string
  default_remark: string | null
  active: boolean
  items: KitItem[]
  created_at: ISODateTime | null
  updated_at: ISODateTime | null
}

export interface KitLine {
  description: string
  product_id: string
  product_code: string | null
  quantity: number
  unit: string
  rate: number | null
  hsn_code: string | null
  sac_code: string | null
  remark: string | null
  origin: LineOrigin
}

export interface KitExpansion {
  kit_id: string
  kit_name: string
  target_sale_type: QuotationCategory
  part_title: string
  units: number
  lines: KitLine[]
  /** Items left out because their product is inactive. */
  skipped: string[]
}

export interface QuoteOptionSlot {
  slot_id: string
  position: number
  slot_type: AccessoryType
  label: string
  qty: number
  default: AccessoryBrief | null
  options: AccessoryBrief[]
}

export interface QuoteOptions {
  product_id: string
  verified: boolean
  slots: QuoteOptionSlot[]
  extras: AccessoryBrief[]
  kits: { kit_id: string; name: string; target_sale_type: QuotationCategory; part_title: string }[]
  inclusions_text: string
}

export interface MasterHistoryEntry {
  event_id: string
  entity: 'compatibility' | 'standard_set' | 'kit'
  entity_id: string
  action: string
  actor_id: string
  actor_name: string | null
  occurred_at: ISODateTime
  before_data: Record<string, unknown> | null
  after_data: Record<string, unknown>
}

export interface AccessoryImportResult {
  dry_run: boolean
  saved: boolean
  summary: { create: number; update: number; error: number }
  rows: { row: number; status: 'create' | 'update' | 'error'; code: string | null; name: string | null; errors: string[] }[]
}

export interface LinkImportResult {
  dry_run: boolean
  saved: boolean
  summary: { create: number; exists: number; error: number }
  rows: {
    row: number
    status: 'create' | 'exists' | 'error'
    model_code: string | null
    accessory_code: string | null
    errors: string[]
  }[]
}
