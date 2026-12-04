// Preview of the server's quotation totals (backend quotations/service.py `_totals`):
// line = qty x rate x duration; taxable = subtotal + freight;
// tax = taxable x tax%; total = taxable + security deposit + tax (no GST on the deposit).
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
  /** BUG-06 (DD-019): Total Basic Amount = taxable. The deposit is never inside it. */
  basic: number
  /** Grand Total / amount payable = taxable + GST + refundable deposit. */
  total: number
}

export function computePartTotals(input: TotalsInput): PartTotals {
  const { subtotal, taxable, tax, total } = computeTotals(input)
  const deposit = round2(num(input.securityDeposit))
  return { subtotal, freight: round2(num(input.freight)), deposit, taxable, tax, basic: taxable, total }
}

/** One printed totals row: label, amount and how it is shown. */
export interface TotalsRow {
  label: string
  value: number | string
  strong?: boolean
  /** GST counted but not printed under the part. */
  muted?: boolean
  /** The last, bold row (Grand Total / Total Amount Payable). */
  grand?: boolean
}

export interface TotalsRowsInput {
  category: string
  subtotal: number | string
  freight: number | string
  deposit: number | string
  taxable: number | string
  tax: number | string
  total: number | string
  /** e.g. "GST @ 18%". */
  taxLabel: string
  showTax: boolean
  /** " of part B" on a multi-part quotation, else "". */
  of?: string
}

/**
 * BUG-06 (DD-019): the totals rows of a part, in the order the PDF prints them. A Rental
 * part with a deposit: Rental Charges, GST on rental, Total Rental Charges (incl. GST),
 * Refundable Security Deposit (no GST), Total Amount Payable. Otherwise Subtotal, Freight,
 * Total Basic Amount, GST, [deposit], Grand Total. The deposit is never in a basic amount.
 */
export function totalsRows(t: TotalsRowsInput): TotalsRow[] {
  const of = t.of ?? ''
  const deposit = num(String(t.deposit))
  const freight = num(String(t.freight))
  const muted = !t.showTax
  if (t.category === 'Rental' && deposit > 0) {
    return [
      { label: `Rental Charges${of}`, value: t.subtotal },
      ...(freight > 0 ? [{ label: 'Freight', value: t.freight }] : []),
      { label: `${t.taxLabel} on Rental Charges`, value: t.tax, muted },
      { label: 'Total Rental Charges (incl. GST)', value: round2(num(String(t.taxable)) + num(String(t.tax))), strong: true },
      { label: 'Refundable Security Deposit (no GST)', value: t.deposit },
      { label: `Total Amount Payable (incl. refundable deposit)${of}`, value: t.total, grand: true },
    ]
  }
  return [
    { label: 'Subtotal', value: t.subtotal },
    ...(freight > 0 ? [{ label: 'Freight', value: t.freight }] : []),
    { label: `Total Basic Amount${of}`, value: t.taxable, strong: true },
    { label: t.taxLabel, value: t.tax, muted },
    ...(deposit > 0 ? [{ label: 'Security deposit (no GST)', value: t.deposit }] : []),
    { label: `Grand Total${of}`, value: t.total, grand: true },
  ]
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
