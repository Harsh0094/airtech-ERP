import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import type { ApiError } from '../../api/client'
import { QUOTATION_CATEGORIES, TAX_TYPES, type QuotationCategory, type TaxType, type TermType } from '../../api/constants'
import { productsApi } from '../../api/products'
import { quotationsApi } from '../../api/quotations'
import { quotationTermsApi } from '../../api/quotationTerms'
import type { AttendeeOption, DamageRow, Product, ProductCategory, TermOption } from '../../api/types'
import { Button, Card, ErrorBanner, Field, Input, Select, Textarea } from '../../components/ui'
import { blocksEnterSubmit } from '../../lib/formKeys'
import { formatMoney } from '../../lib/format'
import {
  applyProduct,
  damageClauseIndex,
  emptyItem,
  lines,
  priceMissing,
  replaceSelectedTerm,
  productRate,
  repriceRows,
  scopeFromClauses,
  scopeKey,
  scopePreviewItems,
  unlinkProduct,
  usesDuration,
  type ItemRow,
  type QuotationFormValues,
} from '../../lib/quotationForm'
import { computeTotals, lineTotal } from '../../lib/totals'
import { useAsync } from '../../lib/useAsync'
import { CategoryPicker, ProductPicker } from './ItemPickers'

// Outright Sale and Rental first: they are the sale types that use master prices (Phase 2).
const SALE_TYPES = [
  'Outright Sale',
  'Rental',
  ...QUOTATION_CATEGORIES.filter((c) => c !== 'Outright Sale' && c !== 'Rental'),
]

/** The quotation builder shared by the create and edit pages. */
export function QuotationForm({
  enquiryId,
  requirement,
  initial,
  categoryLocked = false,
  submitLabel,
  pending,
  error,
  onSubmit,
  onCancel,
}: {
  /** The enquiry quoted against: its contact person goes into the letter body (DD-012). */
  enquiryId: string
  /** The requirement text used in the letter body; the subject is used when it is empty. */
  requirement?: string | null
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

  // The pickers degrade to free text if categories cannot be loaded.
  const categories = useAsync(() => productsApi.categories(), [])

  const replaceRow = (index: number, row: ItemRow) =>
    setV((current) => ({ ...current, items: current.items.map((r, i) => (i === index ? row : r)) }))

  // ---- Item keyboard flow (Phase 4b) ----------------------------------------------------
  // The end of a row tabs to the next row's category, or to "+ Add item" on the last row.
  const categoryInputs = useRef<(HTMLInputElement | null)[]>([])
  const addItemButton = useRef<HTMLButtonElement>(null)
  const focusRow = useRef<number | null>(null)
  useEffect(() => {
    if (focusRow.current === null) return
    categoryInputs.current[focusRow.current]?.focus()
    focusRow.current = null
  }, [v.items.length])
  const nextRow = (index: number) => {
    const next = categoryInputs.current[index + 1]
    if (next) next.focus()
    else addItemButton.current?.focus()
  }
  const addItem = () => {
    focusRow.current = v.items.length
    set('items', [...v.items, emptyItem()])
  }

  const changeSaleType = (saleType: QuotationCategory) => {
    setV((current) => ({ ...current, category: saleType, items: repriceRows(current.items, saleType) }))
    if (!v.termsEdited) void fillTerms(saleType, v.paymentTerms, v.billingTerms)
  }

  // ---- Terms (DD-011) ----------------------------------------------------------------
  const termOptions = useAsync(() => quotationTermsApi.options(), [])
  const paymentOptions = optionValues(termOptions.data, 'Payment', v.paymentTerms)
  const billingOptions = optionValues(termOptions.data, 'Billing', v.billingTerms)
  const [termsError, setTermsError] = useState<ApiError | null>(null)
  const [termsLoading, setTermsLoading] = useState(false)
  const termsRequest = useRef(0)

  /** Replace the terms box with the engine output: master clauses for the sale type, then Payment, then Billing. */
  async function fillTerms(category: QuotationCategory | '', payment: string, billing: string) {
    if (!category) return
    const request = ++termsRequest.current
    setTermsLoading(true)
    try {
      const generated = await quotationTermsApi.preview(category, payment, billing)
      if (request !== termsRequest.current) return
      setTermsError(null)
      setV((current) => ({ ...current, terms: generated.map((t) => t.text).join('\n'), termsEdited: false }))
    } catch (err) {
      if (request === termsRequest.current) setTermsError(err as ApiError)
    } finally {
      if (request === termsRequest.current) setTermsLoading(false)
    }
  }

  function changeSelectedTerm(label: 'Payment' | 'Billing', value: string) {
    const key = label === 'Payment' ? 'paymentTerms' : 'billingTerms'
    if (v.termsEdited) {
      // Keep the user's wording and only swap the Payment/Billing line.
      setV((current) => ({ ...current, [key]: value, terms: replaceSelectedTerm(current.terms, label, value) }))
    } else {
      setV((current) => ({ ...current, [key]: value }))
      void fillTerms(
        v.category,
        label === 'Payment' ? value : v.paymentTerms,
        label === 'Billing' ? value : v.billingTerms,
      )
    }
  }

  // A new quotation opens with its terms (DD-011) and letter body (DD-012) already generated.
  const initialFill = useRef(false)
  useEffect(() => {
    if (initialFill.current) return
    initialFill.current = true
    if (!initial.termsEdited && !initial.terms.trim()) void fillTerms(initial.category, initial.paymentTerms, initial.billingTerms)
    if (!initial.bodyEdited && !initial.bodyText.trim()) void fillBody(initial.attendees, initial.subject)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, on mount
  }, [])

  function refillTerms() {
    if (v.termsEdited && !window.confirm('Replace the edited terms with the current master terms?')) return
    void fillTerms(v.category, v.paymentTerms, v.billingTerms)
  }

  // ---- Letter body (DD-012) -----------------------------------------------------------
  const attendeeOptions = useAsync(() => quotationsApi.attendeeOptions(), [])
  const [bodyError, setBodyError] = useState<ApiError | null>(null)
  const [bodyLoading, setBodyLoading] = useState(false)
  const bodyRequest = useRef(0)

  /** Replace the letter body with the generated wording for these attendees. */
  async function fillBody(attendees: string[], subject: string) {
    if (!enquiryId) return
    const request = ++bodyRequest.current
    setBodyLoading(true)
    try {
      const { body_text } = await quotationsApi.bodyPreview({
        enquiry_id: enquiryId,
        attendees,
        requirement: requirement || null,
        subject: subject.trim() || undefined,
      })
      if (request !== bodyRequest.current) return
      setBodyError(null)
      setV((current) => ({ ...current, bodyText: body_text, bodyEdited: false }))
    } catch (err) {
      if (request === bodyRequest.current) setBodyError(err as ApiError)
    } finally {
      if (request === bodyRequest.current) setBodyLoading(false)
    }
  }

  function changeAttendees(attendees: string[]) {
    set('attendees', attendees)
    if (!v.bodyEdited) void fillBody(attendees, v.subject)
  }

  function regenerateBody() {
    if (v.bodyEdited && !window.confirm('Replace the edited letter body with the generated wording?')) return
    void fillBody(v.attendees, v.subject)
  }

  // ---- Scope of Work (DD-013) ---------------------------------------------------------
  const [scopeError, setScopeError] = useState<ApiError | null>(null)
  const [scopeLoading, setScopeLoading] = useState(false)
  const scopeRequest = useRef(0)

  /**
   * Fetch the default scope for these values. Until the user edits the scope (or with
   * replaceText, the Refill button) the clauses are replaced; after an edit only the
   * damage-table rows follow the items, and the wording is left alone.
   */
  async function fillScope(values: QuotationFormValues, replaceText: boolean) {
    if (!values.category || !enquiryId) return
    const request = ++scopeRequest.current
    setScopeLoading(true)
    try {
      const preview = await quotationsApi.scopePreview({
        enquiry_id: enquiryId,
        category: values.category,
        security_deposit: Number(values.deposit || 0),
        items: scopePreviewItems(values.items),
      })
      if (request !== scopeRequest.current) return
      setScopeError(null)
      const generated = scopeFromClauses(preview.clauses)
      setV((current) =>
        replaceText || !current.scopeEdited
          ? { ...current, ...generated, scopeSubtitle: preview.subtitle, scopeEdited: false }
          : {
              ...current,
              scopeTable:
                current.scopeTable && generated.scopeTable
                  ? { ...current.scopeTable, rows: generated.scopeTable.rows }
                  : current.scopeTable,
            },
      )
    } catch (err) {
      if (request === scopeRequest.current) setScopeError(err as ApiError)
    } finally {
      if (request === scopeRequest.current) setScopeLoading(false)
    }
  }

  // Refresh when the sale type, the equipment or "has a deposit" changes. A saved
  // quotation opens with its snapshot, so nothing is fetched until the user changes one.
  const currentScopeKey = scopeKey(v)
  const lastScopeKey = useRef(initial.scopeEdited ? scopeKey(initial) : '')
  useEffect(() => {
    if (currentScopeKey === lastScopeKey.current) return
    lastScopeKey.current = currentScopeKey
    if (!v.category) return
    const values = v
    const timer = setTimeout(() => void fillScope(values, false), 400)
    return () => clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- keyed on the inputs that decide the scope
  }, [currentScopeKey])

  function refillScope() {
    if (v.scopeEdited && v.scope.trim() && !window.confirm('Replace the edited scope of work with the standard clauses?'))
      return
    void fillScope(v, true)
  }

  const tableAt = damageClauseIndex(v.scope, v.scopeTable)

  function submit(ev: FormEvent) {
    ev.preventDefault()
    if (!v.category) return
    onSubmit(v)
  }

  // Phase 4c: Enter never submits from an input; only the Save button does. Comboboxes
  // handle their own Enter first, textareas keep new lines and buttons keep their click.
  function blockEnterSubmit(ev: KeyboardEvent<HTMLFormElement>) {
    if (blocksEnterSubmit(ev.target as HTMLInputElement, ev.key, ev.nativeEvent.isComposing)) ev.preventDefault()
  }

  return (
    <form onSubmit={submit} onKeyDown={blockEnterSubmit} className="space-y-6">
      <ErrorBanner error={error} />
      <Card title="Header">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Field
            label="Sale type"
            required
            hint={
              categoryLocked
                ? 'Cannot be changed after the quotation is created.'
                : 'Sets the product price used: sale price or rental price.'
            }
          >
            <Select
              value={v.category}
              onChange={(ev) => changeSaleType(ev.target.value as QuotationCategory)}
              options={SALE_TYPES}
              placeholder="Select…"
              disabled={categoryLocked}
              required
              autoFocus={!categoryLocked}
            />
          </Field>
          <Field label="Subject" required className="md:col-span-2">
            <Input
              value={v.subject}
              onChange={(ev) => set('subject', ev.target.value)}
              // With no enquiry requirement, the body quotes the subject: refresh it once typed.
              onBlur={() => !v.bodyEdited && !requirement && void fillBody(v.attendees, v.subject)}
              required
              maxLength={1000}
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
        title="Letter"
        actions={
          <Button size="sm" variant="secondary" onClick={regenerateBody} loading={bodyLoading}>
            Regenerate
          </Button>
        }
      >
        <ErrorBanner error={attendeeOptions.error ?? bodyError} className="mb-4" />
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Field label="Our attendee(s) / met with" hint="Who from Airtech met the customer. Optional.">
            <AttendeePicker options={attendeeOptions.data ?? []} value={v.attendees} onChange={changeAttendees} />
          </Field>
          <Field
            label="Letter body"
            className="md:col-span-2"
            hint={
              v.bodyEdited
                ? 'Edited for this quotation. Printed above the items and saved as is.'
                : 'Generated from the contact, attendees and requirement. You can edit it before saving.'
            }
          >
            <Textarea
              value={v.bodyText}
              onChange={(ev) => setV((current) => ({ ...current, bodyText: ev.target.value, bodyEdited: true }))}
              rows={7}
              maxLength={5000}
            />
          </Field>
        </div>
      </Card>

      <Card
        title="Items"
        actions={
          <Button ref={addItemButton} size="sm" variant="secondary" onClick={addItem}>
            + Add item
          </Button>
        }
      >
        <div className="space-y-3">
          <div className="grid grid-cols-12 gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <span className="col-span-2">Category</span>
            <span className="col-span-3">Product</span>
            <span className="col-span-1">Qty</span>
            <span className="col-span-2">Rate (₹)</span>
            <span className="col-span-1">Unit</span>
            <span className="col-span-1">{usesDuration(v.category) ? 'Duration' : ''}</span>
            <span className="col-span-2 text-right">Line total</span>
          </div>
          {v.items.map((row, i) => (
            <ItemEditor
              key={i}
              row={row}
              saleType={v.category}
              categories={categories.data ?? []}
              canRemove={v.items.length > 1}
              onChange={(next) => replaceRow(i, next)}
              onRemove={() => set('items', v.items.filter((_, j) => j !== i))}
              categoryRef={(el) => {
                categoryInputs.current[i] = el
              }}
              onNextRow={() => nextRow(i)}
            />
          ))}
          <p className="text-xs text-slate-500">
            Pick a category and product with the keyboard (type, ↑/↓, Enter), or leave Product empty and type a free-text
            description. After a product, Tab goes Qty → {usesDuration(v.category) ? 'Duration → ' : ''}next row (Rate
            first when the price is missing).
          </p>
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

      <Card
        title="Terms & Conditions"
        actions={
          <Button size="sm" variant="secondary" onClick={refillTerms} disabled={!v.category} loading={termsLoading}>
            Refill from master
          </Button>
        }
      >
        <ErrorBanner error={termOptions.error ?? termsError} className="mb-4" />
        <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2">
          <Field label="Payment terms">
            <Select
              value={v.paymentTerms}
              onChange={(ev) => changeSelectedTerm('Payment', ev.target.value)}
              options={paymentOptions}
              placeholder="None"
            />
          </Field>
          <Field label="Billing terms">
            <Select
              value={v.billingTerms}
              onChange={(ev) => changeSelectedTerm('Billing', ev.target.value)}
              options={billingOptions}
              placeholder="None"
            />
          </Field>
        </div>
        <Field
          label="Terms & Conditions"
          hint={
            v.termsEdited
              ? 'One per line. Edited for this quotation. Saved as a snapshot: later master changes do not affect it.'
              : 'One per line. Filled from the terms master for the sale type. You can edit them before saving.'
          }
        >
          <Textarea
            value={v.terms}
            onChange={(ev) => setV((current) => ({ ...current, terms: ev.target.value, termsEdited: true }))}
            rows={Math.min(14, Math.max(4, lines(v.terms).length + 1))}
          />
        </Field>
      </Card>

      <Card
        title={v.scopeSubtitle ? `Scope of Work (${v.scopeSubtitle})` : 'Scope of Work'}
        actions={
          <Button size="sm" variant="secondary" onClick={refillScope} disabled={!v.category} loading={scopeLoading}>
            Refill
          </Button>
        }
      >
        <ErrorBanner error={scopeError} className="mb-4" />
        <Field
          label="Clauses"
          hint={
            v.scopeEdited
              ? 'One per line. Edited for this quotation and saved as a snapshot. Printed on its own page.'
              : v.category === 'Rental'
                ? 'One per line. The standard rental clauses for this customer; you can edit them before saving.'
                : 'One per line. Optional: no standard scope for this sale type. Printed on its own page.'
          }
        >
          <Textarea
            value={v.scope}
            onChange={(ev) => setV((current) => ({ ...current, scope: ev.target.value, scopeEdited: true }))}
            rows={Math.min(16, Math.max(4, lines(v.scope).length + 1))}
          />
        </Field>
        {v.scopeTable && v.scopeTable.rows.length > 0 && (
          <div className="mt-4">
            {tableAt >= 0 ? (
              <p className="mb-2 text-xs text-slate-500">
                Damage charges, printed under clause {tableAt + 1}. The rows follow the equipment in the items.
              </p>
            ) : (
              <p className="mb-2 text-xs font-medium text-amber-700">
                No clause mentions the “below table”, so this damage table will not be saved. Use Refill to restore it.
              </p>
            )}
            <DamageTable rows={v.scopeTable.rows} note={v.scopeTable.note} />
          </div>
        )}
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

/** Multi-select of Airtech users: chosen names as removable chips, plus a select to add one. */
function AttendeePicker({
  options,
  value,
  onChange,
}: {
  options: AttendeeOption[]
  value: string[]
  onChange: (ids: string[]) => void
}) {
  const nameOf = (id: string) => options.find((o) => o.user_id === id)?.name ?? 'Unknown user'
  const remaining = options.filter((o) => !value.includes(o.user_id)).map((o) => ({ value: o.user_id, label: o.name }))
  return (
    <div className="space-y-2">
      {value.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {value.map((id) => (
            <span key={id} className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2 py-0.5 text-sm text-indigo-800">
              {nameOf(id)}
              <button
                type="button"
                aria-label={`Remove ${nameOf(id)}`}
                onClick={() => onChange(value.filter((v) => v !== id))}
                className="text-indigo-400 hover:text-indigo-800"
              >
                ✕
              </button>
            </span>
          ))}
        </div>
      )}
      <Select
        value=""
        onChange={(ev) => ev.target.value && onChange([...value, ev.target.value])}
        options={remaining}
        placeholder={value.length ? 'Add another…' : 'Add attendee…'}
        aria-label="Add attendee"
      />
    </div>
  )
}

/** Active preset values of one type, plus the saved value if it is no longer an active preset. */
function optionValues(options: TermOption[] | null | undefined, type: TermType, current: string) {
  const values = (options ?? []).filter((o) => o.term_type === type).map((o) => o.term_value)
  return current && !values.includes(current) ? [...values, current] : values
}

/** DD-013: read-only view of the damage-charge rows (Sr. No., description, basic rate). */
export function DamageTable({ rows, note }: { rows: DamageRow[]; note?: string }) {
  return (
    <div>
      <div className="max-h-64 overflow-y-auto rounded-md border border-slate-200">
        <table className="w-full text-xs">
          <thead className="sticky top-0 bg-slate-50 text-left text-slate-500">
            <tr>
              <th className="w-14 px-2 py-1 text-center">Sr. No.</th>
              <th className="px-2 py-1">Description</th>
              <th className="w-24 px-2 py-1 text-right">Basic Rate</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((r, i) => (
              <tr key={`${r.sr ?? i}-${r.description}`}>
                <td className="px-2 py-1 text-center tabular-nums">{r.sr ?? i + 1}</td>
                <td className="px-2 py-1">{r.description}</td>
                <td className="px-2 py-1 text-right tabular-nums">{r.rate}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {note && <p className="mt-1 text-xs text-slate-500">{note}</p>}
    </div>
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

/** One quotation line: category → product → qty → rate, then description and code. */
function ItemEditor({
  row,
  saleType,
  categories,
  canRemove,
  onChange,
  onRemove,
  categoryRef,
  onNextRow,
}: {
  row: ItemRow
  saleType: QuotationCategory | ''
  categories: ProductCategory[]
  canRemove: boolean
  onChange: (row: ItemRow) => void
  onRemove: () => void
  categoryRef: (el: HTMLInputElement | null) => void
  onNextRow: () => void
}) {
  const productRef = useRef<HTMLInputElement>(null)
  const qtyRef = useRef<HTMLInputElement>(null)
  const rateRef = useRef<HTMLInputElement>(null)
  const durationRef = useRef<HTMLInputElement>(null)
  const descriptionRef = useRef<HTMLInputElement>(null)
  // True while the row is in the "price missing" flow: Rate first, then Qty.
  const rateFirst = useRef(false)
  const field = (key: keyof ItemRow) => (ev: { target: { value: string } }) => onChange({ ...row, [key]: ev.target.value })
  const hasDuration = usesDuration(saleType)

  function pickProduct(product: Product) {
    const next = applyProduct(row, product, saleType)
    onChange(next)
    // DD-010: a missing price is never filled in, so send the user to the rate.
    rateFirst.current = next.rate === ''
    const target = rateFirst.current ? rateRef : qtyRef
    requestAnimationFrame(() => target.current?.focus())
  }

  // Phase 4b Tab order: [Rate →] Qty → Duration (not for Outright Sale) → next row.
  // A free-text line also visits an empty Rate and the Description. Unit is click-only.
  const afterRow = () => {
    if (!row.description.trim()) descriptionRef.current?.focus()
    else onNextRow()
  }
  const afterQty = () => {
    if (hasDuration) durationRef.current?.focus()
    else afterRow()
  }
  function tabFrom(ev: KeyboardEvent<HTMLInputElement>, from: 'quantity' | 'rate' | 'duration') {
    // Phase 4c: Enter in Qty or Duration moves on like Tab (it never submits the form).
    const enterAsTab = ev.key === 'Enter' && (from === 'quantity' || from === 'duration')
    if ((ev.key !== 'Tab' && !enterAsTab) || ev.shiftKey) return
    ev.preventDefault()
    if (from === 'duration') afterRow()
    else if (from === 'quantity' && row.rate === '' && !rateFirst.current) rateRef.current?.focus()
    else if (from === 'rate' && rateFirst.current) {
      rateFirst.current = false
      qtyRef.current?.focus()
    } else afterQty()
  }

  const master = row.product ? productRate(row.product, saleType) : null
  const missing = row.product ? priceMissing(row.product, saleType) : false
  const overridden = row.product !== null && row.rateOverridden && master !== null && Number(row.rate) !== master

  return (
    <div className="space-y-1.5 rounded-md border border-slate-100 p-2">
      <div className="grid grid-cols-12 items-start gap-2">
        <div className="col-span-2">
          <CategoryPicker
            categories={categories}
            inputRef={categoryRef}
            value={row.category_id}
            onSelect={(c) => {
              onChange({ ...row, category_id: c.category_id })
              requestAnimationFrame(() => productRef.current?.focus())
            }}
          />
        </div>
        <div className="col-span-3 flex items-center gap-1">
          <div className="flex-1">
            <ProductPicker
              categoryId={row.category_id}
              label={row.productLabel}
              saleType={saleType}
              onSelect={pickProduct}
              inputRef={productRef}
            />
          </div>
          {row.product_id && (
            <button
              type="button"
              tabIndex={-1}
              title="Unlink product (keep the text as a free-text line)"
              onClick={() => onChange(unlinkProduct(row))}
              className="rounded px-1 text-xs text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            >
              unlink
            </button>
          )}
        </div>
        <Input
          ref={qtyRef}
          className="col-span-1 px-2"
          type="number"
          min="0"
          step="any"
          value={row.quantity}
          onChange={field('quantity')}
          onKeyDown={(ev) => tabFrom(ev, 'quantity')}
          aria-label="Quantity"
          required
        />
        <div className="col-span-2">
          <Input
            ref={rateRef}
            type="number"
            min="0"
            step="0.01"
            value={row.rate}
            onChange={(ev) => onChange({ ...row, rate: ev.target.value, rateOverridden: row.product !== null })}
            onKeyDown={(ev) => tabFrom(ev, 'rate')}
            aria-label="Rate"
            required
          />
          {missing && row.rate === '' && (
            <span className="mt-0.5 block text-xs font-medium text-amber-700">Price missing — enter manually</span>
          )}
          {overridden && <span className="mt-0.5 block text-xs text-slate-500">Master price {formatMoney(master)}</span>}
          {row.rate_unit && <span className="mt-0.5 block text-xs text-slate-500">{row.rate_unit}</span>}
        </div>
        <Input className="col-span-1 px-2" value={row.unit} onChange={field('unit')} aria-label="Unit" tabIndex={-1} />
        {hasDuration ? (
          <Input
            ref={durationRef}
            className="col-span-1 px-2"
            type="number"
            min="0"
            step="any"
            value={row.duration}
            onChange={field('duration')}
            onKeyDown={(ev) => tabFrom(ev, 'duration')}
            aria-label="Duration"
            title="Months/periods for rental or AMC"
          />
        ) : (
          <span className="col-span-1" />
        )}
        <div className="col-span-2 flex items-center justify-end gap-2 pt-2">
          <span className="text-sm tabular-nums text-slate-900">{formatMoney(lineTotal(row))}</span>
          <button
            type="button"
            aria-label="Remove item"
            disabled={!canRemove}
            onClick={onRemove}
            className="rounded px-1.5 text-slate-400 hover:bg-slate-100 hover:text-rose-600 disabled:opacity-30"
          >
            ✕
          </button>
        </div>
      </div>
      <div className="grid grid-cols-12 gap-2">
        <Input
          className="col-span-9"
          value={row.description}
          ref={descriptionRef}
          onChange={field('description')}
          placeholder="Description"
          aria-label="Description"
          required
        />
        <Input
          className="col-span-3 px-2"
          value={row.product_code}
          onChange={field('product_code')}
          placeholder="Code"
          aria-label="Product code"
        />
      </div>
    </div>
  )
}
