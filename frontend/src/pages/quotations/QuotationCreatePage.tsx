import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ApiError } from '../../api/client'
import { QUOTATION_CATEGORIES, TAX_TYPES, type QuotationCategory, type TaxType } from '../../api/constants'
import { enquiriesApi } from '../../api/enquiries'
import { quotationsApi } from '../../api/quotations'
import { Button, Card, ErrorBanner, Field, Input, Loading, PageHeader, Select, Textarea } from '../../components/ui'
import { formatMoney } from '../../lib/format'
import { computeTotals, lineTotal } from '../../lib/totals'
import { useAction, useAsync } from '../../lib/useAsync'

interface ItemRow {
  description: string
  product_code: string
  quantity: string
  unit: string
  rate: string
  duration: string
}

const emptyItem = (): ItemRow => ({ description: '', product_code: '', quantity: '1', unit: 'Nos', rate: '', duration: '1' })

/** Quotation builder. Quotation categories share values with enquiry categories. */
export function QuotationCreatePage() {
  const [params] = useSearchParams()
  const enquiryId = params.get('enquiry') ?? ''
  const navigate = useNavigate()
  const enquiry = useAsync(() => enquiriesApi.get(enquiryId), [enquiryId])

  const [category, setCategory] = useState<QuotationCategory | ''>('')
  const [subject, setSubject] = useState('')
  const [validity, setValidity] = useState('30')
  const [taxPercent, setTaxPercent] = useState('18')
  const [taxType, setTaxType] = useState<TaxType>('GST')
  const [freight, setFreight] = useState('0')
  const [deposit, setDeposit] = useState('0')
  const [items, setItems] = useState<ItemRow[]>([emptyItem()])
  const [terms, setTerms] = useState('')
  const [scope, setScope] = useState('')
  const { pending, error, run } = useAction()

  const e = enquiry.data
  const effectiveCategory = category || (e?.enquiry_category as QuotationCategory | undefined) || ''
  const totals = computeTotals({ items, freight, taxPercent, securityDeposit: deposit })

  const update = (index: number, key: keyof ItemRow, value: string) =>
    setItems((rows) => rows.map((r, i) => (i === index ? { ...r, [key]: value } : r)))

  const lines = (text: string) =>
    text
      .split('\n')
      .map((l) => l.trim())
      .filter(Boolean)

  async function onSubmit(ev: FormEvent) {
    ev.preventDefault()
    if (!effectiveCategory) return
    const created = await run(() =>
      quotationsApi.create({
        enquiry_id: enquiryId,
        category: effectiveCategory,
        subject: subject.trim(),
        requirement: e?.requirement,
        validity_days: Number(validity),
        tax_percent: Number(taxPercent),
        tax_type: taxType,
        freight: Number(freight || 0),
        security_deposit: Number(deposit || 0),
        terms: lines(terms),
        scope_clauses: lines(scope),
        items: items.map((r, i) => ({
          description: r.description.trim(),
          product_code: r.product_code.trim() || null,
          quantity: r.quantity,
          unit: r.unit.trim() || 'Nos',
          rate: r.rate || '0',
          duration: r.duration || '1',
          position: i + 1,
        })),
      }),
    )
    if (created) navigate(`/quotations/${created.quotation_id}`, { replace: true })
  }

  if (!enquiryId) return <ErrorBanner error={new ApiError(0, 'Open a new quotation from an enquiry page.')} />
  if (enquiry.loading && !e) return <Loading />
  if (enquiry.error) return <ErrorBanner error={enquiry.error} />

  return (
    <>
      <PageHeader
        title="New quotation"
        subtitle={
          <>
            For{' '}
            <Link to={`/enquiries/${enquiryId}`} className="text-indigo-600 hover:underline">
              {e?.enquiry_number}
            </Link>{' '}
            · {e?.customer_name}
          </>
        }
      />
      <form onSubmit={onSubmit} className="space-y-6">
        <ErrorBanner error={error} />
        <Card title="Header">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <Field label="Subject" required className="md:col-span-2">
              <Input value={subject} onChange={(ev) => setSubject(ev.target.value)} required maxLength={1000} />
            </Field>
            <Field label="Category" required>
              <Select
                value={effectiveCategory}
                onChange={(ev) => setCategory(ev.target.value as QuotationCategory)}
                options={QUOTATION_CATEGORIES}
                placeholder="Select…"
                required
              />
            </Field>
            <Field label="Validity (days)" required>
              <Input type="number" min="1" max="365" value={validity} onChange={(ev) => setValidity(ev.target.value)} required />
            </Field>
            <Field label="Tax %" required>
              <Input type="number" min="0" max="100" step="0.01" value={taxPercent} onChange={(ev) => setTaxPercent(ev.target.value)} required />
            </Field>
            <Field label="Tax type">
              <Select value={taxType} onChange={(ev) => setTaxType(ev.target.value as TaxType)} options={TAX_TYPES} />
            </Field>
          </div>
        </Card>

        <Card
          title="Items"
          actions={
            <Button size="sm" variant="secondary" onClick={() => setItems((rows) => [...rows, emptyItem()])}>
              + Add item
            </Button>
          }
        >
          <div className="space-y-2">
            <div className="grid grid-cols-12 gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
              <span className="col-span-4">Description</span>
              <span className="col-span-1">Code</span>
              <span className="col-span-1">Qty</span>
              <span className="col-span-1">Unit</span>
              <span className="col-span-2">Rate (₹)</span>
              <span className="col-span-1">Duration</span>
              <span className="col-span-2 text-right">Line total</span>
            </div>
            {items.map((row, i) => (
              <div key={i} className="grid grid-cols-12 items-center gap-2">
                <Input className="col-span-4" value={row.description} onChange={(ev) => update(i, 'description', ev.target.value)} required />
                <Input className="col-span-1 px-2" value={row.product_code} onChange={(ev) => update(i, 'product_code', ev.target.value)} />
                <Input
                  className="col-span-1 px-2"
                  type="number"
                  min="0"
                  step="any"
                  value={row.quantity}
                  onChange={(ev) => update(i, 'quantity', ev.target.value)}
                  required
                />
                <Input className="col-span-1 px-2" value={row.unit} onChange={(ev) => update(i, 'unit', ev.target.value)} />
                <Input
                  className="col-span-2"
                  type="number"
                  min="0"
                  step="0.01"
                  value={row.rate}
                  onChange={(ev) => update(i, 'rate', ev.target.value)}
                  required
                />
                <Input
                  className="col-span-1 px-2"
                  type="number"
                  min="0"
                  step="any"
                  value={row.duration}
                  onChange={(ev) => update(i, 'duration', ev.target.value)}
                  title="Months/periods for rental or AMC; 1 for outright sale"
                />
                <div className="col-span-2 flex items-center justify-end gap-2">
                  <span className="text-sm tabular-nums text-slate-900">{formatMoney(lineTotal(row))}</span>
                  <button
                    type="button"
                    aria-label="Remove item"
                    disabled={items.length === 1}
                    onClick={() => setItems((rows) => rows.filter((_, j) => j !== i))}
                    className="rounded px-1.5 text-slate-400 hover:bg-slate-100 hover:text-rose-600 disabled:opacity-30"
                  >
                    ✕
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div className="mt-6 flex flex-col gap-6 border-t border-slate-100 pt-4 md:flex-row md:justify-between">
            <div className="grid grid-cols-2 gap-4 md:w-80">
              <Field label="Freight (₹)">
                <Input type="number" min="0" step="0.01" value={freight} onChange={(ev) => setFreight(ev.target.value)} />
              </Field>
              <Field label="Security deposit (₹)">
                <Input type="number" min="0" step="0.01" value={deposit} onChange={(ev) => setDeposit(ev.target.value)} />
              </Field>
            </div>
            <dl className="w-full space-y-1 text-sm md:w-72">
              <Row label="Subtotal" value={totals.subtotal} />
              <Row label="+ Freight" value={Number(freight || 0)} />
              <Row label="Taxable amount" value={totals.taxable} />
              <Row label={`${taxType} @ ${taxPercent || 0}%`} value={totals.tax} />
              <Row label="+ Security deposit" value={Number(deposit || 0)} />
              <div className="flex justify-between border-t border-slate-200 pt-2 text-base font-semibold text-slate-900">
                <dt>Total</dt>
                <dd className="tabular-nums">{formatMoney(totals.total)}</dd>
              </div>
              <p className="text-xs text-slate-500">Preview; the server calculates the saved totals.</p>
            </dl>
          </div>
        </Card>

        <Card title="Terms & scope">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Field label="Terms" hint="One per line">
              <Textarea value={terms} onChange={(ev) => setTerms(ev.target.value)} rows={4} />
            </Field>
            <Field label="Scope clauses" hint="One per line">
              <Textarea value={scope} onChange={(ev) => setScope(ev.target.value)} rows={4} />
            </Field>
          </div>
        </Card>

        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => navigate(-1)}>
            Cancel
          </Button>
          <Button type="submit" loading={pending}>
            Save draft
          </Button>
        </div>
      </form>
    </>
  )
}

function Row({ label, value }: { label: string; value: number }) {
  return (
    <div className="flex justify-between text-slate-600">
      <dt>{label}</dt>
      <dd className="tabular-nums text-slate-900">{formatMoney(value)}</dd>
    </div>
  )
}
