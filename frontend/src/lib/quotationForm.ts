import type { DepositMode, DurationUnit, QuotationCategory, TaxType, TermType } from '../api/constants'
import type {
  DamageRow,
  LineOrigin,
  Product,
  ProductCategory,
  Quotation,
  QuotationItem,
  QuotationInclusion,
  QuotationItemIn,
  QuotationPart,
  QuotationPartIn,
  ScopeClause,
  ScopePreviewRequest,
  TermOption,
} from '../api/types'

// Form values and conversions for the quotation create and edit pages (F19).
// DD-014: a quotation has one or more parts (Part A, Part B, …). The header holds what is
// shared (subject, validity, tax type, letter); each part holds its sale type, items,
// terms, scope, money and note.

/** Master prices kept on a row picked from the product master (not sent to the API). */
export type PickedProduct = Pick<
  Product,
  | 'sale_price'
  | 'rental_price'
  | 'sale_price_missing'
  | 'rental_price_missing'
  | 'rental_period_unit'
  | 'rental_price_daily'
  | 'rental_price_daily_missing'
>

export interface ItemRow {
  description: string
  product_code: string
  quantity: string
  unit: string
  rate: string
  rate_unit: string
  duration: string
  /** DD-019: Rental lines are quoted per day or per month. */
  duration_unit: DurationUnit
  /** DD-019: printed under the description as a yellow "Note:". */
  note: string
  /** Phase 2 product link. Empty for free-text lines. */
  category_id: string
  product_id: string
  /** Text shown in the product picker, e.g. "Kenwood K90T". */
  productLabel: string
  /** Master prices, known only for products picked on this page. */
  product: PickedProduct | null
  /** True once the user types a rate: a later Sale type change leaves it alone. */
  rateOverridden: boolean
  /** DD-014: group within the part, HSN / SAC codes, remark and locations (one per line). */
  group_no: number
  hsn_code: string
  sac_code: string
  remark: string
  locations_title: string
  locations: string
  /** DD-015 (6c): accessories printed in "along with …" (a snapshot), see lib/accessoryForm.ts. */
  inclusions: QuotationInclusion[]
  /** Where the line came from (standard set, kit, extra) and its default values, for the "changed" tag. */
  origin: LineOrigin | null
  /** Ties kit and extra lines to their main line. '' for an ordinary line. */
  linkKey: string
  /**
   * 6d: client-only identity of the row for the life of the form (React key, edits, focus).
   * Never sent to the API. Rows shift when kits or extras are added, so nothing may use the index.
   */
  rowId: string
  /**
   * 6d: security deposit per unit of the product (its snapshot once saved), '' when unknown.
   * Rental parts only. Shown in the form; the server keeps its own snapshot on save.
   */
  depositPerUnit: string
}

export interface GroupValues {
  group_no: number
  /** Shown in the form only (the PDF prints just the 1a / 2a numbering). */
  title: string
}

/** DD-014: one part of the quotation being edited. */
export interface PartValues {
  /** React key; stable for the life of the form. */
  key: string
  /** The stored part's id (edit page), '' for a part added in this form. */
  part_id: string
  category: QuotationCategory | ''
  title: string
  /** Print GST rows and Grand Total under the part. null = the default for its sale type. */
  showTax: boolean | null
  note: string
  /** DD-019: the unit new Rental lines of this part start with. */
  durationUnit: DurationUnit
  groups: GroupValues[]
  taxPercent: string
  freight: string
  /** The deposit typed by Sales. Used only when depositOverridden (Rental) or for other sale types. */
  deposit: string
  /** 6d: Rental: true once Sales typed a deposit; otherwise it is Σ qty × deposit per unit. */
  depositOverridden: boolean
  /** DD-021: Rental: computed ("auto") or no deposit ("none"); '' = the Admin default. */
  depositMode: DepositMode | ''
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
}

export interface QuotationFormValues {
  subject: string
  validity: string
  taxType: TaxType
  /** DD-012: user ids of the Airtech people who met the customer. */
  attendees: string[]
  /** DD-012: the letter body. Generated until the user edits it. */
  bodyText: string
  bodyEdited: boolean
  parts: PartValues[]
}

let rowIds = 0
/** A new client-only row id (6d). */
export const newRowId = () => `row-${++rowIds}`

export const emptyItem = (group_no = 1): ItemRow => ({
  description: '',
  product_code: '',
  quantity: '1',
  unit: 'Nos',
  rate: '',
  rate_unit: '',
  duration: '1',
  duration_unit: 'month',
  note: '',
  category_id: '',
  product_id: '',
  productLabel: '',
  product: null,
  rateOverridden: false,
  group_no,
  hsn_code: '',
  sac_code: '',
  remark: '',
  locations_title: '',
  locations: '',
  inclusions: [],
  origin: null,
  linkKey: '',
  rowId: newRowId(),
  depositPerUnit: '',
})

let partKeys = 0
const newPartKey = () => `part-${++partKeys}`

export const emptyPart = (category: QuotationCategory | '' = '', title = ''): PartValues => ({
  key: newPartKey(),
  part_id: '',
  category,
  title,
  showTax: null,
  note: '',
  durationUnit: 'month',
  groups: [{ group_no: 1, title: '' }],
  taxPercent: '18',
  freight: '0',
  deposit: '0',
  depositOverridden: false,
  depositMode: '',
  items: [emptyItem()],
  terms: '',
  termsEdited: false,
  // 6d: an Outright Sale part pays in Advance unless another option is chosen.
  paymentTerms: defaultPayment(category),
  billingTerms: '',
  scope: '',
  scopeTable: null,
  scopeSubtitle: '',
  scopeEdited: false,
})

export const emptyQuotation = (category: QuotationCategory | '' = ''): QuotationFormValues => ({
  subject: '',
  validity: '30',
  taxType: 'GST',
  attendees: [],
  bodyText: '',
  bodyEdited: false,
  parts: [emptyPart(category)],
})

export const EMPTY_QUOTATION: QuotationFormValues = emptyQuotation()

/** DD-020: the values without client-only ids (row ids, part keys), for "has it changed?". */
export const comparableValues = (values: QuotationFormValues) => ({
  ...values,
  parts: values.parts.map(({ key: _key, ...p }) => ({ ...p, items: p.items.map(({ rowId: _rowId, ...r }) => r) })),
})

/**
 * DD-020: form values restored from a local draft, with fresh client-only row ids and part
 * keys (the counters restart after a reload, so stored ids could collide with new rows).
 * Link keys are kept: they tie kit and extra lines to their main line.
 */
export function reviveFormValues(values: QuotationFormValues): QuotationFormValues {
  return {
    ...values,
    parts: values.parts.map((p) => ({
      ...p,
      key: newPartKey(),
      items: p.items.map((r) => ({ ...emptyItem(r.group_no), ...r, rowId: newRowId() })),
    })),
  }
}

/** 6d: the default Payment of a new part: "Advance" for Outright Sale (backend engine.default_payment). */
export function defaultPayment(category: QuotationCategory | '') {
  return isOutright(category) ? 'Advance' : ''
}

/** DD-016 rule 7: Outright Sale and Accessories (Outright) behave as an outright sale (backend parts.is_outright). */
/** A function declaration (hoisted): EMPTY_QUOTATION calls it while the module loads. */
export function isOutright(category: QuotationCategory | '' | null | undefined) {
  return category === 'Outright Sale' || category === 'Accessories (Outright)'
}

// ---- Security deposit (6d) ----------------------------------------------------------

const round2 = (n: number) => Math.round(n * 100) / 100

/** DD-019: a month counts as 30 days. A Rental line carries a deposit only from 30 days. */
export const DAYS_PER_MONTH = 30
export const DEPOSIT_MIN_DAYS = 30

/** DD-019: a line's rental period in days (backend parts.line_days). */
export const lineDays = (r: Pick<ItemRow, 'duration'> & Partial<Pick<ItemRow, 'duration_unit'>>) =>
  (Number(r.duration) || 1) * (r.duration_unit === 'day' ? 1 : DAYS_PER_MONTH)

/** Σ quantity × deposit per unit of the lines rented for 30 days or more (backend parts.deposit_total). */
export function computedDeposit(
  items: (Pick<ItemRow, 'quantity' | 'depositPerUnit'> & Partial<Pick<ItemRow, 'duration' | 'duration_unit'>>)[],
) {
  return round2(
    items
      .filter((r) => lineDays({ duration: r.duration ?? '1', duration_unit: r.duration_unit }) >= DEPOSIT_MIN_DAYS)
      .reduce((sum, r) => sum + (Number(r.quantity) || 0) * (Number(r.depositPerUnit) || 0), 0),
  )
}

/** DD-021: the deposit choice in force: the part's own, else the Admin default. */
export const depositModeOf = (part: Partial<Pick<PartValues, 'depositMode'>>, fallback: DepositMode = 'auto'): DepositMode =>
  part.depositMode || fallback

/** The deposit a part carries: computed for Rental unless overridden or "none", none for Outright Sale. */
export function effectiveDeposit(
  part: Pick<PartValues, 'category' | 'deposit' | 'depositOverridden' | 'items'> & Partial<Pick<PartValues, 'depositMode'>>,
  defaultMode: DepositMode = 'auto',
) {
  if (isOutright(part.category)) return 0
  if (part.category === 'Rental' && depositModeOf(part, defaultMode) === 'none') return 0
  if (part.category === 'Rental' && !part.depositOverridden) return computedDeposit(part.items)
  return round2(Number(part.deposit) || 0)
}

/** True when a Rental product line has no known deposit yet (a line saved before 6d): the server fills it on save. */
export const depositPending = (part: Pick<PartValues, 'category' | 'depositOverridden' | 'items'>) =>
  part.category === 'Rental' && !part.depositOverridden && part.items.some((r) => r.product_id && r.depositPerUnit === '')

// ---- Validity (6d) -----------------------------------------------------------------------

/** Every validity clause shows the quotation's validity days (backend engine.apply_validity). */
export function applyValidity(terms: string, days: string | number) {
  const n = Math.trunc(Number(days))
  if (!(n > 0)) return terms
  return terms
    .split('\n')
    .map((line) => (/\bvalid(ity)?\b/i.test(line) ? line.replace(/\d+\s*-?\s*days?\b/i, `${n} days`) : line))
    .join('\n')
}

// QUOTATION_CATEGORIES (api/constants.ts) with Outright Sale and Rental first: they are the
// sale types that use master prices (Phase 2). Spelled out because this module only takes
// type imports (node --test runs it directly).
export const SALE_TYPES: QuotationCategory[] = ['Rental', 'Outright Sale', 'Airtime/Frequency', 'CAMC', 'NAMC', 'Accessories (Outright)']

/** DD-016 rule 7: CAMC and NAMC are stored as such but shown grouped under AMC. */
const SALE_TYPE_LABELS: Partial<Record<QuotationCategory, string>> = { CAMC: 'AMC – CAMC', NAMC: 'AMC – NAMC' }

export const saleTypeLabel = (category: QuotationCategory | string) =>
  SALE_TYPE_LABELS[category as QuotationCategory] ?? category

/** DD-019: the Days / Months choice of a Rental line or part. */
export const DURATION_UNIT_OPTIONS: { value: DurationUnit; label: string }[] = [
  { value: 'month', label: 'Months' },
  { value: 'day', label: 'Days' },
]

/** Select options for a sale-type dropdown: stored value, display label. */
export const SALE_TYPE_OPTIONS = SALE_TYPES.map((value) => ({ value, label: saleTypeLabel(value) }))

/** DD-016 rule 4: subject templates for the given sale type first, then the rest, each in admin order. */
export function orderedSubjects<T extends { sale_type: string | null; display_order: number; subject_text: string }>(
  templates: readonly T[],
  saleType: string | null | undefined,
): T[] {
  const rank = (t: T) => (saleType && t.sale_type === saleType ? 0 : 1)
  return [...templates].sort(
    (a, b) => rank(a) - rank(b) || a.display_order - b.display_order || a.subject_text.localeCompare(b.subject_text),
  )
}

/** DD-016 rule 5: validity must be 1-120 days. */
export const MAX_VALIDITY_DAYS = 120

export function validityError(value: string) {
  const n = Number(value)
  return Number.isInteger(n) && n >= 1 && n <= MAX_VALIDITY_DAYS ? undefined : `Validity must be 1 to ${MAX_VALIDITY_DAYS} days`
}

/** Active preset values of one type, plus the saved value if it is no longer an active preset. */
export function optionValues(options: TermOption[] | null | undefined, type: TermType, current: string) {
  const values = (options ?? []).filter((o) => o.term_type === type).map((o) => o.term_value)
  return current && !values.includes(current) ? [...values, current] : values
}

// ---- Parts and groups (DD-014) --------------------------------------------------------

/** DD-016 rule 7: up to 26 parts, Part A to Part Z (backend parts.LETTERS). */
export const PART_LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
export const MAX_PARTS = PART_LETTERS.length
export const partLetter = (index: number) => PART_LETTERS[index] ?? String(index + 1)

/** Default of "Print GST & Grand Total": off only for an Outright Sale part of a multi-part quotation. */
export const defaultShowTax = (category: QuotationCategory | '', multi: boolean) =>
  !(multi && isOutright(category))

export const effectiveShowTax = (part: Pick<PartValues, 'showTax' | 'category'>, multi: boolean) =>
  part.showTax ?? defaultShowTax(part.category, multi)

/** Item indexes in printed order: by group number, keeping the order within a group. */
export function orderedIndexes(items: Pick<ItemRow, 'group_no'>[]) {
  return items
    .map((item, index) => ({ group: item.group_no || 1, index }))
    .sort((a, b) => a.group - b.group || a.index - b.index)
    .map((x) => x.index)
}

/** Printed Sr. No. per item index (backend quotations/parts.py `item_numbers`, on printed order). */
export function itemNumbers(items: Pick<ItemRow, 'group_no'>[]): string[] {
  const order = orderedIndexes(items)
  const groups = [...new Set(order.map((i) => items[i].group_no || 1))]
  const out: string[] = new Array(items.length)
  if (groups.length <= 1) {
    order.forEach((index, n) => (out[index] = `${String(n + 1).padStart(2, '0')}.`))
    return out
  }
  const seen = new Map<number, number>()
  for (const index of order) {
    const g = items[index].group_no || 1
    const n = seen.get(g) ?? 0
    seen.set(g, n + 1)
    out[index] = `${groups.indexOf(g) + 1}${suffix(n)}.`
  }
  return out
}

function suffix(n: number): string {
  let out = ''
  let i = n + 1
  while (i > 0) {
    const rest = (i - 1) % 26
    out = String.fromCharCode(97 + rest) + out
    i = Math.floor((i - 1) / 26)
  }
  return out
}

/** The groups a part uses (its items' group numbers), with their titles. */
export function partGroups(part: Pick<PartValues, 'groups' | 'items'>): GroupValues[] {
  const titles = new Map(part.groups.map((g) => [g.group_no, g.title]))
  const used = [...new Set([...part.groups.map((g) => g.group_no), ...part.items.map((i) => i.group_no || 1)])]
  return used.sort((a, b) => a - b).map((group_no) => ({ group_no, title: titles.get(group_no) ?? '' }))
}

/** Equipment named in a part's lines, for the {equipment} placeholder of a note preset. */
export function equipmentText(items: Pick<ItemRow, 'description' | 'productLabel'>[], categoryNames: string[] = []) {
  const text = [...items.map((i) => `${i.description} ${i.productLabel}`), ...categoryNames].join(' ').toLowerCase()
  const found: string[] = []
  if (/walkie|handset|portable/.test(text)) found.push('Walkie-talkie')
  if (/base station|base radio/.test(text)) found.push('Base Station')
  if (/amplifier/.test(text)) found.push('Amplifier')
  if (found.length <= 1) return found[0] ?? 'equipment'
  return `${found.slice(0, -1).join(', ')} and ${found[found.length - 1]}`
}

export const fillPreset = (preset: string, equipment: string) => preset.replaceAll('{equipment}', equipment)

/** Phase 6a: the preset notes of a part, each with its complete text ready to insert. */
export const presetChoices = (presets: string[], equipment: string) =>
  presets.map((preset, index) => ({ index, text: fillPreset(preset, equipment) }))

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
export function scopeFromClauses(clauses: ScopeClause[]): Pick<PartValues, 'scope' | 'scopeTable'> {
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
export const scopeKey = (v: Pick<PartValues, 'category' | 'items' | 'deposit'>) =>
  JSON.stringify([v.category, scopePreviewItems(v.items), Number(v.deposit || 0) > 0])

// ---- Product auto-fill (Phase 2) --------------------------------------------------

/**
 * The master price for the sale type: sale_price for Outright Sale, rental_price for
 * Rental. Null when the price is missing (DD-010: never auto-fill a missing price) or
 * the sale type has no product price (Airtime/Frequency, CAMC, NAMC).
 */
export function productRate(
  p: PickedProduct,
  saleType: QuotationCategory | '',
  unit: DurationUnit = 'month',
): number | null {
  if (isOutright(saleType)) return p.sale_price_missing ? null : p.sale_price
  if (saleType === 'Rental' && unit === 'day') return dailyMissing(p) ? null : (p.rental_price_daily ?? null)
  if (saleType === 'Rental') return p.rental_price_missing ? null : p.rental_price
  return null
}

/** DD-019: the daily price is missing when blank. It is never worked out from the monthly price. */
const dailyMissing = (p: PickedProduct) =>
  p.rental_price_daily_missing ?? (p.rental_price_daily === null || p.rental_price_daily === undefined)

/** True when the sale type uses a master price and that price is missing. */
export function priceMissing(p: PickedProduct, saleType: QuotationCategory | '', unit: DurationUnit = 'month') {
  if (isOutright(saleType)) return p.sale_price_missing
  if (saleType === 'Rental') return unit === 'day' ? dailyMissing(p) : p.rental_price_missing
  return false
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

/** DD-019: "per day" / "per month" on a Rental line (backend parts.rate_unit_for). */
const rentalUnit = (_p: PickedProduct | null, saleType: QuotationCategory | '', unit: DurationUnit = 'month') =>
  saleType === 'Rental' ? `per ${unit}` : ''

/**
 * DD-019: switch a line between Days and Months. Its rate follows the master price for
 * the new unit unless the user typed it; a missing daily price leaves the rate blank.
 */
export function setRowUnit(row: ItemRow, unit: DurationUnit, saleType: QuotationCategory | ''): ItemRow {
  const next = { ...row, duration_unit: unit, rate_unit: rentalUnit(row.product, saleType, unit) }
  if (!row.product || row.rateOverridden) return next
  const rate = productRate(row.product, saleType, unit)
  const origin = row.origin ? { ...row.origin, default: { ...row.origin.default, rate } } : row.origin
  return { ...next, rate: rate === null ? '' : String(rate), origin }
}

/** DD-021 (#18): the description followed by "along with <text>" when the master has one. */
export function withAlongWith(description: string, alongWith: string | null | undefined) {
  const text = (alongWith ?? '').trim().replace(/^along with\s+/i, '')
  if (!text) return description
  return description ? `${description.replace(/[\s.,]+$/, '')} along with ${text}` : text
}

/** Outright Sale has no duration: it is hidden on the form and fixed at 1. */
export const usesDuration = (saleType: QuotationCategory | '') => !isOutright(saleType)

/** Fill a row from a picked product. Quantity (and duration, where used) are left as typed. */
export function applyProduct(row: ItemRow, p: Product, saleType: QuotationCategory | ''): ItemRow {
  const picked: PickedProduct = {
    sale_price: p.sale_price,
    rental_price: p.rental_price,
    sale_price_missing: p.sale_price_missing,
    rental_price_missing: p.rental_price_missing,
    rental_period_unit: p.rental_period_unit,
    rental_price_daily: p.rental_price_daily ?? null,
    rental_price_daily_missing: p.rental_price_daily_missing ?? (p.rental_price_daily === null || p.rental_price_daily === undefined),
  }
  const rate = productRate(picked, saleType, row.duration_unit)
  return {
    ...row,
    category_id: p.category_id,
    product_id: p.product_id,
    productLabel: productLabel(p),
    product: picked,
    // DD-021 (#18): "Amplifier along with N-male Connectors, …" from the product / category text.
    description: withAlongWith(productDescription(p), p.along_with),
    product_code: p.product_code,
    unit: p.unit || 'Nos',
    rate: rate === null ? '' : String(rate),
    rate_unit: rentalUnit(picked, saleType, row.duration_unit),
    duration: usesDuration(saleType) ? row.duration : '1',
    rateOverridden: false,
    // DD-014: the product's HSN / SAC codes; a code typed on a free-text line is kept otherwise.
    hsn_code: p.hsn_code ?? row.hsn_code,
    sac_code: p.sac_code ?? row.sac_code,
    depositPerUnit: p.deposit_amount === undefined || p.deposit_amount === null ? '' : String(p.deposit_amount),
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
    const rate = productRate(r.product, saleType, r.duration_unit)
    // DD-015 (6c): the snapshot follows the master price the line now shows.
    const origin = r.origin ? { ...r.origin, default: { ...r.origin.default, rate } } : r.origin
    return { ...r, rate: rate === null ? '' : String(rate), rate_unit: rentalUnit(r.product, saleType, r.duration_unit), origin }
  })
}

/** 6d: replace the row with this id by `update(row)`, on the latest items. Other rows are untouched. */
export const updateRowById = (items: ItemRow[], rowId: string, update: (row: ItemRow) => ItemRow): ItemRow[] =>
  items.map((r) => (r.rowId === rowId ? update(r) : r))

/** 6d: the items without the row of this id. */
export const removeRowById = (items: ItemRow[], rowId: string): ItemRow[] => items.filter((r) => r.rowId !== rowId)

/** Unlink a row from the product master, keeping its text and numbers as free text. */
export const unlinkProduct = (row: ItemRow): ItemRow => ({ ...row, product_id: '', productLabel: '', product: null })

// ---- Conversions ------------------------------------------------------------------

function itemRowFromSaved(i: QuotationItem): ItemRow {
  return {
    ...emptyItem(i.group_no ?? 1),
    description: i.description,
    product_code: i.product_code ?? '',
    quantity: String(i.quantity),
    unit: i.unit ?? 'Nos',
    // DD-015 (6c): a blank rate stays blank.
    rate: i.rate === null || i.rate === undefined ? '' : String(i.rate),
    rate_unit: i.rate_unit ?? '',
    duration: String(i.duration ?? 1),
    duration_unit: i.duration_unit ?? 'month',
    note: i.note ?? '',
    // DD-017 (BUG-04): the category comes back from the linked product, so the picker keeps it.
    category_id: (i.product_id && i.category_id) || '',
    product_id: i.product_id ?? '',
    productLabel: i.product_id ? i.product_code || 'Linked product' : '',
    // A saved rate is never re-priced silently.
    rateOverridden: true,
    hsn_code: i.hsn_code ?? '',
    sac_code: i.sac_code ?? '',
    remark: i.remark ?? '',
    locations_title: i.locations_title ?? '',
    locations: (i.locations ?? []).join('\n'),
    inclusions: i.inclusions ?? [],
    origin: i.origin ?? null,
    linkKey: i.link_key ?? '',
    depositPerUnit: i.deposit_per_unit === null || i.deposit_per_unit === undefined ? '' : String(i.deposit_per_unit),
  }
}

/** Form values of a saved part. Its terms and scope are snapshots: marked edited, never refilled silently. */
export function partFromSaved(p: Pick<QuotationPart, 'category' | 'items' | 'terms' | 'scope_clauses'> &
  Partial<QuotationPart>): PartValues {
  const items = [...(p.items ?? [])].sort((a, b) => a.position - b.position)
  return {
    ...emptyPart(p.category, p.title ?? ''),
    part_id: p.part_id ?? '',
    showTax: p.show_tax ?? null,
    note: p.note ?? '',
    durationUnit: p.duration_unit ?? 'month',
    groups: (p.groups ?? []).map((g) => ({ group_no: g.group_no, title: g.title ?? '' })),
    taxPercent: String(p.tax_percent ?? 18),
    freight: String(p.freight ?? 0),
    deposit: String(p.security_deposit ?? 0),
    depositOverridden: p.deposit_overridden ?? false,
    // DD-021: a saved Rental part without a choice (before DD-021) computes its deposit.
    depositMode: p.deposit_mode ?? (p.category === 'Rental' ? 'auto' : ''),
    items: items.length ? items.map(itemRowFromSaved) : [emptyItem()],
    terms: (p.terms ?? []).join('\n'),
    termsEdited: true,
    paymentTerms: p.payment_terms ?? '',
    billingTerms: p.billing_terms ?? '',
    ...scopeFromClauses(p.scope_clauses ?? []),
    scopeSubtitle: p.scope_subtitle ?? '',
    scopeEdited: true,
  }
}

/** Form values from a saved quotation, for the edit page (F19). */
export function valuesFromQuotation(q: Quotation): QuotationFormValues {
  const parts = q.parts?.length
    ? q.parts.map(partFromSaved)
    : // A quotation read before Phase 5 has no parts: its header is the single part.
      [
        partFromSaved({
          category: q.category,
          items: q.items,
          terms: q.terms,
          scope_clauses: q.scope_clauses,
          scope_subtitle: q.scope_subtitle,
          tax_percent: q.tax_percent,
          freight: q.freight,
          security_deposit: q.security_deposit,
          payment_terms: q.payment_terms,
          billing_terms: q.billing_terms,
        }),
      ]
  return {
    subject: q.subject,
    validity: String(q.validity_days ?? 30),
    taxType: q.tax_type ?? 'GST',
    attendees: q.attendees ?? [],
    bodyText: q.body_text ?? '',
    // A saved body is a snapshot: never regenerate it silently.
    bodyEdited: !!q.body_text,
    parts,
  }
}

export const lines = (text: string) =>
  text
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean)

export const itemsPayload = (items: ItemRow[], rental = false): QuotationItemIn[] =>
  orderedIndexes(items).map((index, n) => {
    const r = items[index]
    return {
      description: r.description.trim(),
      product_id: r.product_id || null,
      product_code: r.product_code.trim() || null,
      quantity: r.quantity,
      unit: r.unit.trim() || 'Nos',
      // DD-015 (6c): a blank rate is sent as blank, never as 0. It blocks Submit for approval.
      rate: r.rate.trim() === '' ? null : r.rate,
      rate_unit: r.rate_unit.trim() || null,
      duration: r.duration || '1',
      // DD-019: only Rental lines carry a unit.
      duration_unit: rental ? r.duration_unit : null,
      note: r.note.trim() || null,
      position: n + 1,
      group_no: r.group_no || 1,
      hsn_code: r.hsn_code.trim() || null,
      sac_code: r.sac_code.trim() || null,
      remark: r.remark.trim() || null,
      locations_title: r.locations_title.trim() || null,
      locations: lines(r.locations),
      inclusions: r.inclusions,
      origin: r.origin,
      link_key: r.linkKey || null,
    }
  })

/**
 * The `parts` sent to the API. On create an untouched scope is left to the server (it
 * generates it from the saved items, DD-013). On edit the scope is always sent.
 */
export function partsPayload(parts: PartValues[], mode: 'create' | 'edit'): QuotationPartIn[] {
  return parts.map((p) => {
    const category = p.category as QuotationPartIn['category']
    const used = partGroups(p)
    return {
      ...(p.part_id ? { part_id: p.part_id } : {}),
      category,
      title: p.title.trim() || null,
      show_tax: p.showTax,
      note: p.note.trim() || null,
      duration_unit: p.category === 'Rental' ? p.durationUnit : null,
      groups: used.map((g) => ({ group_no: g.group_no, title: g.title.trim() || null })),
      tax_percent: Number(p.taxPercent || 0),
      freight: Number(p.freight || 0),
      // 6d: a Rental part's deposit is recomputed by the server unless Sales overrode it.
      security_deposit: effectiveDeposit(p),
      deposit_overridden: p.category === 'Rental' ? p.depositOverridden : null,
      // DD-021: unsent ('') lets the server apply the Admin default.
      deposit_mode: p.category === 'Rental' && p.depositMode ? p.depositMode : null,
      terms: lines(p.terms),
      payment_terms: p.paymentTerms || null,
      billing_terms: p.billingTerms || null,
      scope_clauses: mode === 'edit' || p.scopeEdited ? scopePayload(p.scope, p.scopeTable) : undefined,
      items: itemsPayload(p.items, p.category === 'Rental'),
    }
  })
}
