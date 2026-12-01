import type { QuotationCategory, TaxType } from '../api/constants'
import type { Quotation, QuotationItemIn } from '../api/types'

// Form values and conversions for the quotation create and edit pages (F19).

export interface ItemRow {
  description: string
  product_code: string
  quantity: string
  unit: string
  rate: string
  duration: string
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
  terms: string
  scope: string
}

export const emptyItem = (): ItemRow => ({ description: '', product_code: '', quantity: '1', unit: 'Nos', rate: '', duration: '1' })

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
  scope: '',
}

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
            description: i.description,
            product_code: i.product_code ?? '',
            quantity: String(i.quantity),
            unit: i.unit ?? 'Nos',
            rate: String(i.rate),
            duration: String(i.duration ?? 1),
          }))
      : [emptyItem()],
    terms: q.terms.join('\n'),
    scope: q.scope_clauses.join('\n'),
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
    product_code: r.product_code.trim() || null,
    quantity: r.quantity,
    unit: r.unit.trim() || 'Nos',
    rate: r.rate || '0',
    duration: r.duration || '1',
    position: i + 1,
  }))
