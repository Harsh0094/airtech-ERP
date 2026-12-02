import type { QuotationCategory, TaxType } from '../api/constants'
import type {
  DamageRow,
  Product,
  ProductCategory,
  Quotation,
  QuotationItemIn,
  ScopeClause,
  ScopePreviewRequest,
} from '../api/types'

// Form values and conversions for the quotation create and edit pages (F19).

/** Master prices kept on a row picked from the product master (not sent to the API). */
export type PickedProduct = Pick<
  Product,
  'sale_price' | 'rental_price' | 'sale_price_missing' | 'rental_price_missing' | 'rental_period_unit'
>

export interface ItemRow {
  description: string
  product_code: string
  quantity: string
  unit: string
  rate: string
  rate_unit: string
  duration: string
  /** Phase 2 product link. Empty for free-text lines. */
  category_id: string
  product_id: string
  /** Text shown in the product picker, e.g. "Kenwood K90T". */
  productLabel: string
  /** Master prices, known only for products picked on this page. */
  product: PickedProduct | null
  /** True once the user types a rate: a later Sale type change leaves it alone. */
  rateOverridden: boolean
}

export interface QuotationFormValues {
  category: QuotationCategory | ''
  subject: string
  validity: string
  taxPercent: string
  taxType: TaxType
  freight: string
  deposit: string
  items: ItemRow[]
  /** One term per line. Auto-filled from the terms master until the user edits it (DD-011). */
  terms: string
  /** True once the user typed in the terms box: auto-fill then only swaps the Payment/Billing lines. */
  termsEdited: boolean
  paymentTerms: string
  billingTerms: string
  /** DD-013: Scope of Work clauses, one per line. Auto-filled for Rental until the user edits it. */
  scope: string
  /** DD-013: the damage-charge table printed under its clause. Follows the items; not typed by hand. */
  scopeTable: ScopeTable | null
  scopeSubtitle: string
  /** True once the user typed in the scope box (or opened a saved quotation): auto-fill stops. */
  scopeEdited: boolean
  /** DD-012: user ids of the Airtech people who met the customer. */
  attendees: string[]
  /** DD-012: the letter body. Generated until the user edits it. */
  bodyText: string
  bodyEdited: boolean
}

export const emptyItem = (): ItemRow => ({
  description: '',
  product_code: '',
  quantity: '1',
  unit: 'Nos',
  rate: '',
  rate_unit: '',
  duration: '1',
  category_id: '',
  product_id: '',
  productLabel: '',
  product: null,
  rateOverridden: false,
})

export const EMPTY_QUOTATION: QuotationFormValues = {
  category: '',
  subject: '',
  validity: '30',
  taxPercent: '18',
  taxType: 'GST',
  freight: '0',
  deposit: '0',
  items: [emptyItem()],
  terms: '',
  termsEdited: false,
  paymentTerms: '',
  billingTerms: '',
  scope: '',
  scopeTable: null,
  scopeSubtitle: '',
  scopeEdited: false,
  attendees: [],
  bodyText: '',
  bodyEdited: false,
}

// ---- Terms (DD-011) ------------------------------------------------------------------

/** Same wording as the backend engine's format_selected_term: "Payment: <value>." */
export function formatSelectedTerm(label: 'Payment' | 'Billing', value: string) {
  const v = value
    .trim()
    .replace(new RegExp(`^${label}\\s*:\\s*`, 'i'), '')
    .replace(/[\s.;:]+$/, '')
  return v ? `${label}: ${v}.` : ''
}

/**
 * Swap the "Payment: …" (or "Billing: …") line of edited terms for the new choice.
 * Without such a line the new one is appended. An empty choice removes it.
 */
export function replaceSelectedTerm(terms: string, label: 'Payment' | 'Billing', value: string) {
  const next = formatSelectedTerm(label, value)
  const rows = lines(terms)
  const at = rows.findIndex((r) => new RegExp(`^${label}\\s*:`, 'i').test(r))
  if (at >= 0) {
    if (next) rows[at] = next
    else rows.splice(at, 1)
  } else if (next) {
    rows.push(next)
  }
  return rows.join('\n')
}

// ---- Scope of Work (DD-013) ---------------------------------------------------------

export interface ScopeTable {
  rows: DamageRow[]
  note: string
  /** The clause text the table was attached to. */
  anchor: string
}

/** The standard damage clause says "... the charges mentioned below table shall be paid ...". */
const DAMAGE_CLAUSE = /below table/i

/** Form fields from saved or generated clauses. */
export function scopeFromClauses(clauses: ScopeClause[]): Pick<QuotationFormValues, 'scope' | 'scopeTable'> {
  // An empty table still marks its clause, so rows can appear later when equipment is added.
  const withTable = clauses.find((c) => Array.isArray(c.damage_table))
  return {
    scope: clauses.map((c) => c.text).join('\n'),
    scopeTable: withTable
      ? { rows: withTable.damage_table ?? [], note: withTable.table_note ?? '', anchor: withTable.text }
      : null,
  }
}

/** Line that carries the damage table: its original clause, else the "below table" clause, else -1. */
export function damageClauseIndex(scope: string, table: ScopeTable | null) {
  if (!table) return -1
  const rows = lines(scope)
  const exact = rows.indexOf(table.anchor.trim())
  return exact >= 0 ? exact : rows.findIndex((r) => DAMAGE_CLAUSE.test(r))
}

/** The scope_clauses sent to the API: one clause per line, the table on its clause. */
export function scopePayload(scope: string, table: ScopeTable | null): ScopeClause[] {
  const at = damageClauseIndex(scope, table)
  return lines(scope).map((text, i) =>
    i === at && table
      ? { text, damage_table: table.rows, ...(table.note ? { table_note: table.note } : {}) }
      : { text },
  )
}

/** Inputs of the scope preview: only the fields that decide the equipment. */
export const scopePreviewItems = (items: ItemRow[]): ScopePreviewRequest['items'] =>
  items
    .filter((r) => r.product_id || r.description.trim() || r.product_code.trim())
    .map((r) => ({
      description: r.description.trim() || null,
      product_id: r.product_id || null,
      product_code: r.product_code.trim() || null,
    }))

/** Changes when the default scope could change: sale type, equipment, or whether there is a deposit. */
export const scopeKey = (v: Pick<QuotationFormValues, 'category' | 'items' | 'deposit'>) =>
  JSON.stringify([v.category, scopePreviewItems(v.items), Number(v.deposit || 0) > 0])

// ---- Product auto-fill (Phase 2) --------------------------------------------------

/**
 * The master price for the sale type: sale_price for Outright Sale, rental_price for
 * Rental. Null when the price is missing (DD-010: never auto-fill a missing price) or
 * the sale type has no product price (Airtime/Frequency, CAMC, NAMC).
 */
export function productRate(p: PickedProduct, saleType: QuotationCategory | ''): number | null {
  if (saleType === 'Outright Sale') return p.sale_price_missing ? null : p.sale_price
  if (saleType === 'Rental') return p.rental_price_missing ? null : p.rental_price
  return null
}

/** True when the sale type uses a master price and that price is missing. */
export function priceMissing(p: PickedProduct, saleType: QuotationCategory | '') {
  return (saleType === 'Outright Sale' && p.sale_price_missing) || (saleType === 'Rental' && p.rental_price_missing)
}

/** Category picker matches: prefix first ("H" → Handset), then substring. Active only. */
export function matchCategories(categories: ProductCategory[], text: string) {
  const t = text.trim().toLowerCase()
  const active = categories.filter((c) => c.active)
  if (!t) return active
  const starts = active.filter((c) => c.name.toLowerCase().startsWith(t))
  const contains = active.filter((c) => !c.name.toLowerCase().startsWith(t) && c.name.toLowerCase().includes(t))
  return [...starts, ...contains]
}

export function productLabel(p: Pick<Product, 'brand' | 'model_number'>) {
  return [p.brand, p.model_number].filter(Boolean).join(' ')
}

/** Lower-case letters and digits only: "R7 FKP IS (350MHz)" and "R7 FKP IS 350MHz" compare equal. */
const squash = (s: string | null | undefined) => (s ?? '').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '')

/**
 * The line description for a picked product. Brand and model are never repeated:
 * the name alone when it already names the model (or is part of "brand model"),
 * otherwise "brand model — name".
 */
export function productDescription(p: Pick<Product, 'brand' | 'model_number' | 'name'>) {
  const name = (p.name ?? '').trim()
  const label = productLabel(p)
  const model = squash(p.model_number)
  const n = squash(name)
  if (n && model && n.includes(model)) return name
  if (n && squash(label).includes(n)) return label
  return label && name ? `${label} — ${name}` : label || name
}

const rentalUnit = (p: PickedProduct, saleType: QuotationCategory | '') =>
  saleType === 'Rental' && p.rental_period_unit ? `per ${p.rental_period_unit}` : ''

/** Outright Sale has no duration: it is hidden on the form and fixed at 1. */
export const usesDuration = (saleType: QuotationCategory | '') => saleType !== 'Outright Sale'

/** Fill a row from a picked product. Quantity (and duration, where used) are left as typed. */
export function applyProduct(row: ItemRow, p: Product, saleType: QuotationCategory | ''): ItemRow {
  const picked: PickedProduct = {
    sale_price: p.sale_price,
    rental_price: p.rental_price,
    sale_price_missing: p.sale_price_missing,
    rental_price_missing: p.rental_price_missing,
    rental_period_unit: p.rental_period_unit,
  }
  const rate = productRate(picked, saleType)
  return {
    ...row,
    category_id: p.category_id,
    product_id: p.product_id,
    productLabel: productLabel(p),
    product: picked,
    description: productDescription(p),
    product_code: p.product_code,
    unit: p.unit || 'Nos',
    rate: rate === null ? '' : String(rate),
    rate_unit: rentalUnit(picked, saleType),
    duration: usesDuration(saleType) ? row.duration : '1',
    rateOverridden: false,
  }
}

/**
 * After a Sale type change: re-price product rows whose rate the user has not typed.
 * Outright Sale also resets every duration to 1, since the field is hidden.
 */
export function repriceRows(rows: ItemRow[], saleType: QuotationCategory | ''): ItemRow[] {
  return rows.map((row) => {
    const r = usesDuration(saleType) ? row : { ...row, duration: '1' }
    if (!r.product || r.rateOverridden) return r
    const rate = productRate(r.product, saleType)
    return { ...r, rate: rate === null ? '' : String(rate), rate_unit: rentalUnit(r.product, saleType) }
  })
}

/** Unlink a row from the product master, keeping its text and numbers as free text. */
export const unlinkProduct = (row: ItemRow): ItemRow => ({ ...row, product_id: '', productLabel: '', product: null })

// ---- Conversions ------------------------------------------------------------------

/** Form values from a saved quotation, for the edit page (F19). */
export function valuesFromQuotation(q: Quotation): QuotationFormValues {
  return {
    category: q.category,
    subject: q.subject,
    validity: String(q.validity_days ?? 30),
    taxPercent: String(q.tax_percent ?? 18),
    taxType: q.tax_type ?? 'GST',
    freight: String(q.freight ?? 0),
    deposit: String(q.security_deposit ?? 0),
    items: q.items.length
      ? [...q.items]
          .sort((a, b) => a.position - b.position)
          .map((i) => ({
            ...emptyItem(),
            description: i.description,
            product_code: i.product_code ?? '',
            quantity: String(i.quantity),
            unit: i.unit ?? 'Nos',
            rate: String(i.rate),
            rate_unit: i.rate_unit ?? '',
            duration: String(i.duration ?? 1),
            product_id: i.product_id ?? '',
            productLabel: i.product_id ? i.product_code || 'Linked product' : '',
            // A saved rate is never re-priced silently.
            rateOverridden: true,
          }))
      : [emptyItem()],
    terms: q.terms.join('\n'),
    // Saved terms are a snapshot: never replace them silently with the current master.
    termsEdited: true,
    paymentTerms: q.payment_terms ?? '',
    billingTerms: q.billing_terms ?? '',
    ...scopeFromClauses(q.scope_clauses ?? []),
    scopeSubtitle: q.scope_subtitle ?? '',
    // A saved scope is a snapshot: never regenerate its wording silently.
    scopeEdited: true,
    attendees: q.attendees ?? [],
    bodyText: q.body_text ?? '',
    // A saved body is a snapshot: never regenerate it silently.
    bodyEdited: !!q.body_text,
  }
}

export const lines = (text: string) =>
  text
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean)

export const itemsPayload = (items: ItemRow[]): QuotationItemIn[] =>
  items.map((r, i) => ({
    description: r.description.trim(),
    product_id: r.product_id || null,
    product_code: r.product_code.trim() || null,
    quantity: r.quantity,
    unit: r.unit.trim() || 'Nos',
    rate: r.rate || '0',
    rate_unit: r.rate_unit.trim() || null,
    duration: r.duration || '1',
    position: i + 1,
  }))
