import { useState, type FormEvent } from 'react'
import type { ApiError } from '../../api/client'
import { QUOTATION_CATEGORIES, TAX_TYPES, type QuotationCategory, type TaxType } from '../../api/constants'
import { Button, Card, ErrorBanner, Field, Input, Select, Textarea } from '../../components/ui'
import { formatMoney } from '../../lib/format'
import { emptyItem, type ItemRow, type QuotationFormValues } from '../../lib/quotationForm'
import { computeTotals, lineTotal } from '../../lib/totals'

/** The quotation builder shared by the create and edit pages. */
export function QuotationForm({
  initial,
  categoryLocked = false,
  submitLabel,
  pending,
  error,
  onSubmit,
  onCancel,
}: {
  initial: QuotationFormValues
  /** The backend cannot change a quotation's category after creation, so the edit page shows it read-only. */
  categoryLocked?: boolean
  submitLabel: string
  pending: boolean
  error: ApiError | null
  onSubmit: (values: QuotationFormValues) => void
  onCancel: () => void
}) {
  const [v, setV] = useState<QuotationFormValues>(initial)
  const set = <K extends keyof QuotationFormValues>(key: K, value: QuotationFormValues[K]) =>
    setV((current) => ({ ...current, [key]: value }))
  const totals = computeTotals({ items: v.items, freight: v.freight, taxPercent: v.taxPercent, securityDeposit: v.deposit })

  const update = (index: number, key: keyof ItemRow, value: string) =>
    set(
      'items',
      v.items.map((r, i) => (i === index ? { ...r, [key]: value } : r)),
    )

  function submit(ev: FormEvent) {
    ev.preventDefault()
    if (!v.category) return
    onSubmit(v)
  }

  return (
    <form onSubmit={submit} className="space-y-6">
      <ErrorBanner error={error} />
      <Card title="Header">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Field label="Subject" required className="md:col-span-2">
            <Input value={v.subject} onChange={(ev) => set('subject', ev.target.value)} required maxLength={1000} />
          </Field>
          <Field label="Category" required hint={categoryLocked ? 'Cannot be changed after the quotation is created.' : undefined}>
            <Select
              value={v.category}
              onChange={(ev) => set('category', ev.target.value as QuotationCategory)}
              options={QUOTATION_CATEGORIES}
              placeholder="Select…"
              disabled={categoryLocked}
              required
            />
          </Field>
          <Field label="Validity (days)" required>
            <Input type="number" min="1" max="365" value={v.validity} onChange={(ev) => set('validity', ev.target.value)} required />
          </Field>
          <Field label="Tax %" required>
            <Input
              type="number"
              min="0"
              max="100"
              step="0.01"
              value={v.taxPercent}
              onChange={(ev) => set('taxPercent', ev.target.value)}
              required
            />
          </Field>
          <Field label="Tax type">
            <Select value={v.taxType} onChange={(ev) => set('taxType', ev.target.value as TaxType)} options={TAX_TYPES} />
          </Field>
        </div>
      </Card>

      <Card
        title="Items"
        actions={
          <Button size="sm" variant="secondary" onClick={() => set('items', [...v.items, emptyItem()])}>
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
          {v.items.map((row, i) => (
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
                  disabled={v.items.length === 1}
                  onClick={() => set('items', v.items.filter((_, j) => j !== i))}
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
              <Input type="number" min="0" step="0.01" value={v.freight} onChange={(ev) => set('freight', ev.target.value)} />
            </Field>
            <Field label="Security deposit (₹)">
              <Input type="number" min="0" step="0.01" value={v.deposit} onChange={(ev) => set('deposit', ev.target.value)} />
            </Field>
          </div>
          <dl className="w-full space-y-1 text-sm md:w-72">
            <Row label="Subtotal" value={totals.subtotal} />
            <Row label="+ Freight" value={Number(v.freight || 0)} />
            <Row label="Taxable amount" value={totals.taxable} />
            <Row label={`${v.taxType} @ ${v.taxPercent || 0}%`} value={totals.tax} />
            <Row label="+ Security deposit" value={Number(v.deposit || 0)} />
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
            <Textarea value={v.terms} onChange={(ev) => set('terms', ev.target.value)} rows={4} />
          </Field>
          <Field label="Scope clauses" hint="One per line">
            <Textarea value={v.scope} onChange={(ev) => set('scope', ev.target.value)} rows={4} />
          </Field>
        </div>
      </Card>

      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" loading={pending}>
          {submitLabel}
        </Button>
      </div>
    </form>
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
