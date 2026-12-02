// Preview of the server's quotation totals (backend quotations/service.py `_totals`):
// line = qty x rate x duration; taxable = subtotal + freight;
// tax = taxable x tax%; total = taxable + security deposit + tax.
// The saved quotation's numbers are authoritative.
export interface LineInput {
  quantity: string
  rate: string
  duration: string
}

export interface TotalsInput {
  items: LineInput[]
  freight: string
  taxPercent: string
  securityDeposit: string
}

const round2 = (n: number) => Math.round((n + Number.EPSILON) * 100) / 100
const num = (v: string) => (v !== '' && Number.isFinite(Number(v)) ? Number(v) : 0)

export function lineTotal(item: LineInput) {
  return round2(num(item.quantity) * num(item.rate) * (num(item.duration) || 1))
}

export function computeTotals({ items, freight, taxPercent, securityDeposit }: TotalsInput) {
  const subtotal = round2(items.reduce((sum, i) => sum + lineTotal(i), 0))
  const taxable = round2(subtotal + round2(num(freight)))
  const tax = round2((taxable * num(taxPercent)) / 100)
  const total = round2(taxable + round2(num(securityDeposit)) + tax)
  return { subtotal, taxable, tax, total }
}

// DD-014: per-part totals (backend quotations/parts.py `part_totals`) and the quotation's
// overall totals, the sums over its parts.
export interface PartTotals {
  subtotal: number
  freight: number
  deposit: number
  taxable: number
  tax: number
  /** Total Basic Amount = taxable + security deposit. */
  basic: number
  /** Grand Total = Total Basic Amount + GST. */
  total: number
}

export function computePartTotals(input: TotalsInput): PartTotals {
  const { subtotal, taxable, tax, total } = computeTotals(input)
  const deposit = round2(num(input.securityDeposit))
  return { subtotal, freight: round2(num(input.freight)), deposit, taxable, tax, basic: round2(taxable + deposit), total }
}

export function computeOverall(parts: PartTotals[]): PartTotals {
  const sum = (key: keyof PartTotals) => round2(parts.reduce((s, p) => s + p[key], 0))
  return {
    subtotal: sum('subtotal'),
    freight: sum('freight'),
    deposit: sum('deposit'),
    taxable: sum('taxable'),
    tax: sum('tax'),
    basic: sum('basic'),
    total: sum('total'),
  }
}
