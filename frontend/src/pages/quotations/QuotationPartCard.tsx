import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import type { ApiError } from '../../api/client'
import type { DepositMode, DurationUnit, QuotationCategory } from '../../api/constants'
import { quotationsApi } from '../../api/quotations'
import { quotationTermsApi } from '../../api/quotationTerms'
import type { AccessoryBrief, DamageRow, KitExpansion, Product, ProductCategory, QuoteOptions, TermOption } from '../../api/types'
import { Button, Card, ErrorBanner, Field, Input, Select, Textarea } from '../../components/ui'
import {
  addExtra,
  describedText,
  extraChoices,
  fillFromOptions,
  lineChanges,
  newLinkKey,
  removeExtra,
  type ExtraMode,
  type LinkedKit,
} from '../../lib/accessoryForm'
import { formatMoney } from '../../lib/format'
import {
  applyProduct,
  computedDeposit,
  damageClauseIndex,
  defaultPayment,
  defaultShowTax,
  depositModeOf,
  depositPending,
  effectiveDeposit,
  effectiveShowTax,
  emptyItem,
  equipmentText,
  itemNumbers,
  lines,
  optionValues,
  orderedIndexes,
  partGroups,
  partLetter,
  presetChoices,
  removeRowById,
  updateRowById,
  priceMissing,
  productRate,
  replaceSelectedTerm,
  repriceRows,
  scopeFromClauses,
  scopeKey,
  scopePreviewItems,
  setRowUnit,
  DURATION_UNIT_OPTIONS,
  SALE_TYPE_OPTIONS,
  isOutright,
  unlinkProduct,
  usesDuration,
  type ItemRow,
  type PartValues,
} from '../../lib/quotationForm'
import { computePartTotals, lineTotal, totalsRows } from '../../lib/totals'
import { CategoryPicker, ProductPicker } from './ItemPickers'
import { loadQuoteOptions } from '../../api/accessories'
import { KitPrompts, LineAccessories } from './LineAccessories'
import type { KitPromptState } from '../../lib/kitPrompts'

export type PartUpdate = (update: (part: PartValues) => PartValues) => void

/**
 * DD-014: one part (Part A, Part B, …) of the quotation being built: its sale type and
 * title, grouped items (Phase 2 keyboard entry), money, terms (DD-011), Scope of Work
 * for Rental (DD-013), note and the "print GST" choice.
 */
export function QuotationPartCard({
  part,
  index,
  count,
  enquiryId,
  categories,
  termOptions,
  notePresets,
  onChange,
  onMove,
  onRemove,
  linkedKits = [],
  onApplyKit,
  onRescaleKit,
  kitPrompts,
  onOfferKits,
  onDismissKitPrompt,
  validityDays = '',
  depositDefault = 'auto',
}: {
  part: PartValues
  index: number
  count: number
  enquiryId: string
  categories: ProductCategory[]
  termOptions: TermOption[] | undefined
  notePresets: Record<string, string[]>
  onChange: PartUpdate
  onMove: (delta: -1 | 1) => void
  onRemove: () => void
  /** DD-015 (6c): kits already added in the whole quotation, by main-line link key. */
  linkedKits?: LinkedKit[]
  /** Put an expanded kit into the quotation (it may create the Outright Sale part as Part A). */
  onApplyKit?: (expansion: KitExpansion, linkKey: string) => void
  onRescaleKit?: (kit: LinkedKit, units: number) => void
  /** 6d: kit prompt state of the whole form, keyed by link key (see lib/kitPrompts.ts). */
  kitPrompts?: KitPromptState
  onOfferKits?: (linkKey: string) => void
  onDismissKitPrompt?: (key: string) => void
  /** 6d: the quotation's validity days, shown in the validity clause of generated terms. */
  validityDays?: string
  /** DD-021: the Admin default of a Rental part's deposit, used while the part has no choice. */
  depositDefault?: DepositMode
}) {
  const multi = count > 1
  const letter = partLetter(index)
  // 6d: a Rental part's deposit is Σ qty × deposit per unit unless Sales typed one.
  const deposit = effectiveDeposit(part, depositDefault)
  const depositMode = depositModeOf(part, depositDefault)
  const computed = computedDeposit(part.items)
  const totals = computePartTotals({
    items: part.items,
    freight: part.freight,
    taxPercent: part.taxPercent,
    securityDeposit: String(deposit),
  })
  const set = <K extends keyof PartValues>(key: K, value: PartValues[K]) => onChange((p) => ({ ...p, [key]: value }))
  const groups = partGroups(part)
  const numbers = itemNumbers(part.items)
  const order = orderedIndexes(part.items)

  // ---- Items and groups ------------------------------------------------------------------
  // 6d: rows are addressed by their row id, never by position: kits and extras insert rows.
  const updateRow = (rowId: string, update: (row: ItemRow) => ItemRow) =>
    onChange((p) => ({ ...p, items: updateRowById(p.items, rowId, update) }))
  /** DD-015 (6c): update the main line of a link key once its quote options arrive. */
  const updateMainLine = (linkKey: string, update: (row: ItemRow) => ItemRow) =>
    onChange((p) => ({
      ...p,
      items: p.items.map((r) =>
        r.linkKey === linkKey && r.origin?.source !== 'kit' && r.origin?.source !== 'extra' ? update(r) : r,
      ),
    }))
  const categoryInputs = useRef<Record<string, HTMLInputElement | null>>({})
  const addButtons = useRef<Record<number, HTMLButtonElement | null>>({})
  const focusRow = useRef<string | null>(null)
  useEffect(() => {
    if (focusRow.current === null) return
    categoryInputs.current[focusRow.current]?.focus()
    focusRow.current = null
  }, [part.items.length])

  // The end of a row tabs to the next row of its group, or to that group's "+ Add item".
  const nextRow = (rowId: string) => {
    const at = order.findIndex((i) => part.items[i].rowId === rowId)
    if (at < 0) return
    const group = part.items[order[at]].group_no
    const next = order[at + 1]
    if (next !== undefined && part.items[next].group_no === group) categoryInputs.current[part.items[next].rowId]?.focus()
    else addButtons.current[group]?.focus()
  }
  // DD-019: new Rental lines start with the part's default unit.
  const newRow = (group: number): ItemRow => ({
    ...emptyItem(group),
    duration_unit: part.category === 'Rental' ? part.durationUnit : 'month',
  })
  const addItem = (group: number) => {
    const row = newRow(group)
    focusRow.current = row.rowId
    onChange((p) => ({ ...p, items: [...p.items, row] }))
  }
  const addGroup = () => {
    const group = Math.max(...groups.map((g) => g.group_no)) + 1
    const row = newRow(group)
    focusRow.current = row.rowId
    onChange((p) => ({ ...p, groups: [...partGroups(p), { group_no: group, title: '' }], items: [...p.items, row] }))
  }
  const removeGroup = (group: number) =>
    onChange((p) => ({
      ...p,
      groups: partGroups(p).filter((g) => g.group_no !== group),
      items: p.items.filter((i) => i.group_no !== group),
    }))
  const setGroupTitle = (group: number, title: string) =>
    onChange((p) => ({ ...p, groups: partGroups(p).map((g) => (g.group_no === group ? { ...g, title } : g)) }))

  const changeSaleType = (saleType: QuotationCategory) => {
    // 6d: an Outright Sale part pays in Advance unless another option was chosen.
    const payment = part.paymentTerms || defaultPayment(saleType)
    onChange((p) => ({ ...p, category: saleType, paymentTerms: payment, items: repriceRows(p.items, saleType) }))
    if (!part.termsEdited) void fillTerms(saleType, payment, part.billingTerms)
  }

  // ---- Terms (DD-011) ----------------------------------------------------------------
  const paymentOptions = optionValues(termOptions, 'Payment', part.paymentTerms)
  const billingOptions = optionValues(termOptions, 'Billing', part.billingTerms)
  const [termsError, setTermsError] = useState<ApiError | null>(null)
  const [termsLoading, setTermsLoading] = useState(false)
  const termsRequest = useRef(0)

  /** Replace the terms box with the engine output: master clauses for the sale type, then Payment, then Billing. */
  async function fillTerms(category: QuotationCategory | '', payment: string, billing: string) {
    if (!category) return
    const request = ++termsRequest.current
    setTermsLoading(true)
    try {
      const generated = await quotationTermsApi.preview(category, payment, billing, Number(validityDays) || undefined)
      if (request !== termsRequest.current) return
      setTermsError(null)
      onChange((p) => ({ ...p, terms: generated.map((t) => t.text).join('\n'), termsEdited: false }))
    } catch (err) {
      if (request === termsRequest.current) setTermsError(err as ApiError)
    } finally {
      if (request === termsRequest.current) setTermsLoading(false)
    }
  }

  function changeSelectedTerm(label: 'Payment' | 'Billing', value: string) {
    const key = label === 'Payment' ? 'paymentTerms' : 'billingTerms'
    if (part.termsEdited) {
      // Keep the user's wording and only swap the Payment/Billing line.
      onChange((p) => ({ ...p, [key]: value, terms: replaceSelectedTerm(p.terms, label, value) }))
    } else {
      onChange((p) => ({ ...p, [key]: value }))
      void fillTerms(
        part.category,
        label === 'Payment' ? value : part.paymentTerms,
        label === 'Billing' ? value : part.billingTerms,
      )
    }
  }

  // A new part opens with its terms already generated.
  const initialFill = useRef(false)
  useEffect(() => {
    if (initialFill.current) return
    initialFill.current = true
    if (!part.termsEdited && !part.terms.trim()) void fillTerms(part.category, part.paymentTerms, part.billingTerms)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, on mount
  }, [])

  function refillTerms() {
    if (part.termsEdited && !window.confirm('Replace the edited terms with the current master terms?')) return
    void fillTerms(part.category, part.paymentTerms, part.billingTerms)
  }

  // ---- Scope of Work (DD-013) ---------------------------------------------------------
  const [scopeError, setScopeError] = useState<ApiError | null>(null)
  const [scopeLoading, setScopeLoading] = useState(false)
  const scopeRequest = useRef(0)

  /**
   * Fetch the default scope for this part. Until the user edits the scope (or with
   * replaceText, the Refill button) the clauses are replaced; after an edit only the
   * damage-table rows follow the items, and the wording is left alone.
   */
  async function fillScope(values: PartValues, replaceText: boolean) {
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
      onChange((current) =>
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

  // Refresh when the sale type, the equipment or "has a deposit" changes. A saved part
  // opens with its snapshot, so nothing is fetched until the user changes one.
  // The scope sees the deposit the part carries (computed for Rental, 6d).
  const scopeValues = { ...part, deposit: String(deposit) }
  const currentScopeKey = scopeKey(scopeValues)
  const lastScopeKey = useRef(part.scopeEdited ? scopeKey(scopeValues) : '')
  useEffect(() => {
    if (currentScopeKey === lastScopeKey.current) return
    lastScopeKey.current = currentScopeKey
    if (!part.category) return
    const values = scopeValues
    const timer = setTimeout(() => void fillScope(values, false), 400)
    return () => clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- keyed on the inputs that decide the scope
  }, [currentScopeKey])

  function refillScope() {
    if (part.scopeEdited && part.scope.trim() && !window.confirm('Replace the edited scope of work with the standard clauses?'))
      return
    void fillScope(scopeValues, true)
  }

  const tableAt = damageClauseIndex(part.scope, part.scopeTable)
  const [scopeOpen, setScopeOpen] = useState(false)
  const showScope = scopeOpen || part.category === 'Rental' || part.scope.trim() !== ''

  // ---- Note (DD-014) ------------------------------------------------------------------
  const presets = (part.category && notePresets[part.category]) || []
  const categoryNames = part.items
    .map((i) => categories.find((c) => c.category_id === i.category_id)?.name ?? '')
    .filter(Boolean)
  const equipment = equipmentText(part.items, categoryNames)
  const choices = presetChoices(presets, equipment)
  const [presetsOpen, setPresetsOpen] = useState(false)
  const showTax = effectiveShowTax(part, multi)

  return (
    <Card
      title={
        <span>
          {multi ? `Part ${letter}` : 'Offer'}
          {part.title.trim() && <span className="ml-2 font-normal text-slate-500">{part.title}</span>}
        </span>
      }
      actions={
        multi && (
          <div className="flex gap-1">
            <Button size="sm" variant="secondary" onClick={() => onMove(-1)} disabled={index === 0} aria-label="Move part up">
              ↑
            </Button>
            <Button size="sm" variant="secondary" onClick={() => onMove(1)} disabled={index === count - 1} aria-label="Move part down">
              ↓
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => window.confirm(`Remove Part ${letter} and its items?`) && onRemove()}
            >
              Remove part
            </Button>
          </div>
        )
      }
    >
      <div className="space-y-6">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-6">
          <Field label="Sale type" required className="md:col-span-2" hint="Sets the product price used: sale price or rental price.">
            <Select
              value={part.category}
              onChange={(ev) => changeSaleType(ev.target.value as QuotationCategory)}
              options={SALE_TYPE_OPTIONS}
              placeholder="Select…"
              required
            />
          </Field>
          <Field
            label="Title"
            className="md:col-span-3"
            hint={multi ? `Printed as "Part ${letter}: …" and in the list of parts.` : 'Optional for a single offer.'}
          >
            <Input
              value={part.title}
              onChange={(ev) => set('title', ev.target.value)}
              maxLength={500}
              placeholder="e.g. Outright offer for accessories of Public Mobile Radio Trunking System"
            />
          </Field>
          <Field label="Tax %" required>
            <Input
              type="number"
              min="0"
              max="100"
              step="0.01"
              value={part.taxPercent}
              onChange={(ev) => set('taxPercent', ev.target.value)}
              required
            />
          </Field>
        </div>

        {part.category === 'Rental' && (
          <div className="flex flex-wrap items-end gap-3">
            <Field label="Rental period of new lines" hint="Each line can still be switched between Days and Months.">
              <Select
                className="w-40"
                value={part.durationUnit}
                onChange={(ev) => set('durationUnit', ev.target.value as DurationUnit)}
                options={DURATION_UNIT_OPTIONS}
              />
            </Field>
            <Button
              variant="secondary"
              size="sm"
              onClick={() =>
                onChange((p) => ({ ...p, items: p.items.map((r) => setRowUnit(r, p.durationUnit, p.category)) }))
              }
            >
              Apply to all lines
            </Button>
          </div>
        )}

        <section className="space-y-3">
          <div className="grid grid-cols-12 gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <span className="col-span-2">Category</span>
            <span className="col-span-3">Product</span>
            <span className="col-span-1">Qty</span>
            <span className="col-span-2">Rate (₹)</span>
            <span className="col-span-1">Unit</span>
            <span className="col-span-1">{usesDuration(part.category) ? 'Duration' : ''}</span>
            <span className="col-span-2 text-right">Line total</span>
          </div>
          {groups.map((group, g) => (
            <div key={group.group_no} className={groups.length > 1 ? 'space-y-2 rounded-md bg-slate-50/60 p-2' : 'space-y-2'}>
              {groups.length > 1 && (
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold text-slate-600">Group {g + 1}</span>
                  <Input
                    className="max-w-sm py-1 text-sm"
                    value={group.title}
                    onChange={(ev) => setGroupTitle(group.group_no, ev.target.value)}
                    placeholder="e.g. Base Station items (form only)"
                    aria-label={`Group ${g + 1} title`}
                    maxLength={200}
                  />
                  <button
                    type="button"
                    className="ml-auto text-xs text-slate-400 hover:text-rose-600"
                    onClick={() => window.confirm(`Remove group ${g + 1} and its items?`) && removeGroup(group.group_no)}
                  >
                    Remove group
                  </button>
                </div>
              )}
              {order
                .filter((i) => (part.items[i].group_no || 1) === group.group_no)
                .map((i) => {
                  const row = part.items[i]
                  const rowId = row.rowId
                  return (
                    <ItemEditor
                      key={rowId}
                      row={row}
                      sr={numbers[i]}
                      saleType={part.category}
                      categories={categories}
                      canRemove={part.items.length > 1}
                      onChange={(next) => updateRow(rowId, () => next)}
                      onUpdate={(update) => updateRow(rowId, update)}
                      onRemove={() => onChange((p) => ({ ...p, items: removeRowById(p.items, rowId) }))}
                      categoryRef={(el) => {
                        categoryInputs.current[rowId] = el
                      }}
                      onNextRow={() => nextRow(rowId)}
                      partItems={part.items}
                      linkedKits={linkedKits}
                      onUpdateMainLine={updateMainLine}
                      onAddExtra={(accessory, mode) =>
                        onChange((p) => ({ ...p, items: addExtra(p.items, rowId, accessory, mode, p.category) }))
                      }
                      onRemoveExtra={(accessory) =>
                        onChange((p) => ({ ...p, items: removeExtra(p.items, rowId, accessory.product_id) }))
                      }
                      onApplyKit={onApplyKit}
                      onRescaleKit={onRescaleKit}
                      kitPrompts={kitPrompts}
                      onOfferKits={onOfferKits}
                      onDismissKitPrompt={onDismissKitPrompt}
                    />
                  )
                })}
              <Button
                ref={(el) => {
                  addButtons.current[group.group_no] = el
                }}
                size="sm"
                variant="secondary"
                onClick={() => addItem(group.group_no)}
              >
                + Add item{groups.length > 1 ? ` to group ${g + 1}` : ''}
              </Button>
            </div>
          ))}
          <div className="flex items-center justify-between gap-4">
            <p className="text-xs text-slate-500">
              Pick a category and product with the keyboard (type, ↑/↓, Enter), or leave Product empty and type a
              free-text description. After a product, Tab goes Qty → {usesDuration(part.category) ? 'Duration → ' : ''}next
              row (Rate first when the price is missing). Several groups number lines 1a, 1b, 2a…
            </p>
            <Button size="sm" variant="secondary" onClick={addGroup}>
              + Add group
            </Button>
          </div>
        </section>

        <div className="flex flex-col gap-6 border-t border-slate-100 pt-4 md:flex-row md:justify-between">
          <div className="space-y-3 md:w-96">
            <div className="grid grid-cols-2 gap-4">
              <Field label="Freight (₹)">
                <Input type="number" min="0" step="0.01" value={part.freight} onChange={(ev) => set('freight', ev.target.value)} />
              </Field>
              {part.category === 'Rental' && (
                /* DD-021: computed ("Auto") or no deposit ("None"), e.g. for "Including Damages" quotes. */
                <Field label="Deposit">
                  <Select
                    value={depositMode}
                    onChange={(ev) => set('depositMode', ev.target.value as DepositMode)}
                    options={[
                      { value: 'auto', label: 'Auto (qty × deposit per unit)' },
                      { value: 'none', label: 'None' },
                    ]}
                    aria-label="Deposit"
                  />
                </Field>
              )}
              {part.category === 'Rental' && depositMode === 'none' ? (
                <Field label="Security deposit (₹)" hint="No deposit on this part (no refund clause).">
                  <Input value="0" disabled aria-label="Security deposit" />
                </Field>
              ) : part.category === 'Rental' ? (
                <Field
                  label="Security deposit (₹)"
                  hint={
                    part.depositOverridden
                      ? undefined
                      : depositPending(part)
                        ? 'Qty × deposit per unit. Lines saved before the deposit master get theirs on save.'
                        : 'Qty × deposit per unit (no GST). Type to override.'
                  }
                >
                  <Input
                    type="number"
                    min="0"
                    step="0.01"
                    value={part.depositOverridden ? part.deposit : String(computed)}
                    onChange={(ev) => onChange((p) => ({ ...p, deposit: ev.target.value, depositOverridden: true }))}
                    aria-label="Security deposit"
                  />
                  {part.depositOverridden && (
                    <span className="mt-1 flex items-center gap-2 text-xs">
                      {Number(part.deposit || 0) !== computed && (
                        <span
                          className="rounded bg-amber-50 px-1.5 py-0.5 font-medium text-amber-800 ring-1 ring-inset ring-amber-200"
                          title={`Computed ${formatMoney(computed)} (qty × deposit per unit)`}
                        >
                          changed
                        </span>
                      )}
                      <button
                        type="button"
                        className="text-slate-500 underline hover:text-slate-800"
                        onClick={() => onChange((p) => ({ ...p, depositOverridden: false }))}
                      >
                        Use computed {formatMoney(computed)}
                      </button>
                    </span>
                  )}
                </Field>
              ) : !isOutright(part.category) ? (
                <Field label="Security deposit (₹)">
                  <Input type="number" min="0" step="0.01" value={part.deposit} onChange={(ev) => set('deposit', ev.target.value)} />
                </Field>
              ) : null}
            </div>
            <label className="flex items-start gap-2 text-sm text-slate-700">
              <input
                type="checkbox"
                className="mt-0.5"
                checked={showTax}
                onChange={(ev) => set('showTax', ev.target.checked === defaultShowTax(part.category, multi) ? null : ev.target.checked)}
              />
              <span>
                Print GST and Grand Total under this part
                <span className="block text-xs text-slate-500">
                  Off: only "Total Basic Amount{multi ? ` of part ${letter}` : ''}" is printed (state GST in the terms). GST
                  is still counted in the quotation total.
                </span>
              </span>
            </label>
          </div>
          <dl className="w-full space-y-1 text-sm md:w-72">
            {/* BUG-06 (DD-019): the rows and order the PDF prints. */}
            {totalsRows({
              category: part.category,
              subtotal: totals.subtotal,
              freight: totals.freight,
              deposit: totals.deposit,
              taxable: totals.taxable,
              tax: totals.tax,
              total: totals.total,
              taxLabel: `GST @ ${part.taxPercent || 0}%`,
              showTax,
              of: multi ? ` of part ${letter}` : '',
            }).map((row) =>
              row.grand ? (
                <div key={row.label} className="flex justify-between border-t border-slate-200 pt-2 text-base font-semibold text-slate-900">
                  <dt>{row.label}</dt>
                  <dd className="tabular-nums">{formatMoney(row.value)}</dd>
                </div>
              ) : (
                <MoneyRow key={row.label} label={row.label} value={row.value} strong={row.strong} muted={row.muted} />
              ),
            )}
            <p className="text-xs text-slate-500">Preview; the server calculates the saved totals.</p>
          </dl>
        </div>

        <section>
          <div className="mb-2 flex items-center justify-between gap-2">
            <h4 className="text-sm font-semibold text-slate-800">Note under this part</h4>
            {choices.length > 0 ? (
              <Button
                variant="secondary"
                size="sm"
                aria-expanded={presetsOpen}
                onClick={() => setPresetsOpen((open) => !open)}
              >
                {presetsOpen ? 'Close presets' : `Insert preset note (${choices.length})`}
              </Button>
            ) : (
              <span className="text-xs text-slate-500">No preset notes for {part.category || 'this sale type'}</span>
            )}
          </div>
          {presetsOpen && choices.length > 0 && (
            <ul className="mb-2 space-y-2" aria-label="Preset notes">
              {choices.map((choice) => (
                <li key={choice.index}>
                  <button
                    type="button"
                    className="w-full rounded-md border border-indigo-200 bg-indigo-50 p-2 text-left text-sm text-slate-800 hover:border-indigo-400 hover:bg-indigo-100"
                    onClick={() => {
                      if (part.note.trim() && part.note !== choice.text && !window.confirm('Replace the note with this preset?')) return
                      set('note', choice.text)
                      setPresetsOpen(false)
                    }}
                  >
                    <span className="mb-1 block text-xs font-semibold text-indigo-700">Use this note</span>
                    {choice.text}
                  </button>
                </li>
              ))}
            </ul>
          )}
          <Textarea
            value={part.note}
            onChange={(ev) => set('note', ev.target.value)}
            rows={part.note ? 3 : 2}
            maxLength={3000}
            placeholder="Optional. Printed under the part's totals, e.g. the Airtime offer note for a Rental part."
            aria-label="Note"
          />
        </section>

        <section>
          <div className="mb-2 flex items-center justify-between">
            <h4 className="text-sm font-semibold text-slate-800">Terms &amp; Conditions</h4>
            <Button size="sm" variant="secondary" onClick={refillTerms} disabled={!part.category} loading={termsLoading}>
              Refill from master
            </Button>
          </div>
          <ErrorBanner error={termsError} className="mb-4" />
          <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2">
            <Field label="Payment terms">
              <Select
                value={part.paymentTerms}
                onChange={(ev) => changeSelectedTerm('Payment', ev.target.value)}
                options={paymentOptions}
                placeholder="None"
              />
            </Field>
            <Field label="Billing terms">
              <Select
                value={part.billingTerms}
                onChange={(ev) => changeSelectedTerm('Billing', ev.target.value)}
                options={billingOptions}
                placeholder="None"
              />
            </Field>
          </div>
          <Field
            label="Terms & Conditions"
            hint={
              part.termsEdited
                ? 'One per line. Edited for this part. Saved as a snapshot: later master changes do not affect it.'
                : 'One per line. Filled from the terms master for the sale type. You can edit them before saving.'
            }
          >
            <Textarea
              value={part.terms}
              onChange={(ev) => onChange((p) => ({ ...p, terms: ev.target.value, termsEdited: true }))}
              rows={Math.min(14, Math.max(4, lines(part.terms).length + 1))}
            />
          </Field>
        </section>

        {showScope && (
          <section>
            <div className="mb-2 flex items-center justify-between">
              <h4 className="text-sm font-semibold text-slate-800">
                {part.scopeSubtitle ? `Scope of Work (${part.scopeSubtitle})` : 'Scope of Work'}
              </h4>
              <Button size="sm" variant="secondary" onClick={refillScope} disabled={!part.category} loading={scopeLoading}>
                Refill
              </Button>
            </div>
            <ErrorBanner error={scopeError} className="mb-4" />
            <Field
              label="Clauses"
              hint={
                part.scopeEdited
                  ? 'One per line. Edited for this part and saved as a snapshot. Printed on its own page.'
                  : part.category === 'Rental'
                    ? 'One per line. The standard rental clauses for this customer; you can edit them before saving.'
                    : 'One per line. Optional: no standard scope for this sale type. Printed on its own page.'
              }
            >
              <Textarea
                value={part.scope}
                onChange={(ev) => onChange((p) => ({ ...p, scope: ev.target.value, scopeEdited: true }))}
                rows={Math.min(16, Math.max(4, lines(part.scope).length + 1))}
              />
            </Field>
            {part.scopeTable && part.scopeTable.rows.length > 0 && (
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
                <DamageTable rows={part.scopeTable.rows} note={part.scopeTable.note} />
              </div>
            )}
          </section>
        )}
        {!showScope && (
          <button
            type="button"
            className="text-xs text-indigo-600 hover:underline"
            onClick={() => setScopeOpen(true)}
          >
            + Add a Scope of Work to this part
          </button>
        )}
      </div>
    </Card>
  )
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

export function MoneyRow({
  label,
  value,
  strong,
  muted,
}: {
  label: string
  value: number | string
  strong?: boolean
  muted?: boolean
}) {
  return (
    <div className={`flex justify-between ${strong ? 'font-medium text-slate-800' : 'text-slate-600'} ${muted ? 'opacity-60' : ''}`}>
      <dt>{label}</dt>
      <dd className="tabular-nums text-slate-900">{formatMoney(value)}</dd>
    </div>
  )
}

/** One quotation line: category → product → qty → rate, then description, codes, remark and locations. */
function ItemEditor({
  row,
  sr,
  saleType,
  categories,
  canRemove,
  onChange,
  onUpdate,
  onRemove,
  categoryRef,
  onNextRow,
  partItems,
  linkedKits,
  onUpdateMainLine,
  onAddExtra,
  onRemoveExtra,
  onApplyKit,
  onRescaleKit,
  kitPrompts,
  onOfferKits,
  onDismissKitPrompt,
}: {
  row: ItemRow
  sr: string
  saleType: QuotationCategory | ''
  categories: ProductCategory[]
  canRemove: boolean
  onChange: (row: ItemRow) => void
  /** Update this row from its latest state (for changes made after an await). */
  onUpdate: (update: (row: ItemRow) => ItemRow) => void
  onRemove: () => void
  categoryRef: (el: HTMLInputElement | null) => void
  onNextRow: () => void
  partItems: ItemRow[]
  linkedKits: LinkedKit[]
  onUpdateMainLine: (linkKey: string, update: (row: ItemRow) => ItemRow) => void
  onAddExtra: (accessory: AccessoryBrief, mode: ExtraMode) => void
  onRemoveExtra: (accessory: AccessoryBrief) => void
  onApplyKit?: (expansion: KitExpansion, linkKey: string) => void
  onRescaleKit?: (kit: LinkedKit, units: number) => void
  kitPrompts?: KitPromptState
  onOfferKits?: (linkKey: string) => void
  onDismissKitPrompt?: (key: string) => void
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

  // ---- DD-015 (6c): accessories and kits of a main line ----------------------------------
  const source = row.origin?.source
  const isMain = !!row.product_id && source !== 'kit' && source !== 'extra'
  const [loaded, setLoaded] = useState<QuoteOptions | null>(null)
  const options = isMain && loaded?.product_id === row.product_id ? loaded : null
  const [optionsError, setOptionsError] = useState<ApiError | null>(null)
  useEffect(() => {
    if (!isMain) return
    let live = true
    loadQuoteOptions(row.product_id)
      .then((o) => live && setLoaded(o))
      .catch((err) => live && setOptionsError(err as ApiError))
    return () => {
      live = false
    }
  }, [isMain, row.product_id])
  const linked = row.linkKey ? linkedKits.filter((k) => k.linkKey === row.linkKey) : []
  const changes = lineChanges(row)
  const along = describedText(row.description, row.inclusions)
  const rateBlank = row.rate.trim() === '' && !!(row.description.trim() || row.product_id)

  function applyKitHere(expansion: KitExpansion) {
    // The prompt only shows for a line with a link key (lib/kitPrompts.ts).
    if (row.linkKey) onApplyKit?.(expansion, row.linkKey)
  }

  function pickProduct(product: Product) {
    // DD-015 (6c): a new link key; the standard set fills in once the quote options arrive.
    const linkKey = newLinkKey()
    const next = { ...applyProduct(row, product, saleType), linkKey, inclusions: [], origin: null }
    onChange(next)
    // Kits are offered after a product is picked or its quantity changes in this session.
    onOfferKits?.(linkKey)
    loadQuoteOptions(product.product_id)
      .then((o) => onUpdateMainLine(linkKey, (r) => (r.product_id === product.product_id ? fillFromOptions(r, o) : r)))
      .catch((err) => setOptionsError(err as ApiError))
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

  const master = row.product ? productRate(row.product, saleType, row.duration_unit) : null
  const missing = row.product ? priceMissing(row.product, saleType, row.duration_unit) : false
  const overridden = row.product !== null && row.rateOverridden && master !== null && Number(row.rate) !== master
  const hasExtras = !!(row.note.trim() || row.remark.trim() || row.locations.trim() || row.locations_title.trim())
  const isRental = saleType === 'Rental'

  return (
    <div className="space-y-1.5 rounded-md border border-slate-100 bg-white p-2">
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
          onChange={(ev) => {
            const quantity = ev.target.value
            if (isMain) {
              // A main line saved before 6c has no link key yet: give it one so its kits can follow it.
              const linkKey = row.linkKey || newLinkKey()
              onUpdate((r) => ({ ...r, quantity, linkKey: r.linkKey || linkKey }))
              onOfferKits?.(row.linkKey || linkKey)
            } else {
              onUpdate((r) => ({ ...r, quantity }))
            }
          }}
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
            aria-invalid={rateBlank || undefined}
            className={rateBlank ? 'bg-rose-50 ring-rose-400!' : undefined}
          />
          {rateBlank && (
            <span className="mt-0.5 block text-xs font-medium text-rose-700">
              {missing ? (isRental && row.duration_unit === 'day' ? 'Daily price missing — ' : 'Price missing — ') : ''}Rate
              blank: enter it before Submit for approval
            </span>
          )}
          {overridden && <span className="mt-0.5 block text-xs text-slate-500">Master price {formatMoney(master)}</span>}
          {row.rate_unit && <span className="mt-0.5 block text-xs text-slate-500">{row.rate_unit}</span>}
        </div>
        <Input
          className="col-span-1 px-2"
          value={row.unit}
          onChange={field('unit')}
          aria-label="Unit"
          tabIndex={-1}
          list="quotation-units"
        />
        {hasDuration ? (
          <div className="col-span-1 space-y-1">
            <Input
              ref={durationRef}
              className="px-2"
              type="number"
              min="0"
              step="any"
              value={row.duration}
              onChange={field('duration')}
              onKeyDown={(ev) => tabFrom(ev, 'duration')}
              aria-label="Duration"
              title={isRental ? 'Number of days or months' : 'Months/periods for AMC'}
            />
            {isRental && (
              /* DD-019: Days or Months per Rental line; the rate follows the master price for the unit. */
              <Select
                className="px-1 py-1 text-xs"
                value={row.duration_unit}
                onChange={(ev) => onChange(setRowUnit(row, ev.target.value as DurationUnit, saleType))}
                options={DURATION_UNIT_OPTIONS}
                aria-label="Duration unit"
                tabIndex={-1}
              />
            )}
          </div>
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
      <div className="grid grid-cols-12 items-center gap-2">
        <span className="col-span-1 text-center text-xs font-semibold tabular-nums text-slate-500" title="Printed Sr. No.">
          {sr}
        </span>
        <Input
          className="col-span-5"
          value={row.description}
          ref={descriptionRef}
          onChange={field('description')}
          placeholder="Description"
          aria-label="Description"
          required
        />
        <Input
          className="col-span-2 px-2"
          value={row.hsn_code}
          onChange={field('hsn_code')}
          placeholder="HSN code"
          aria-label="HSN code"
          maxLength={20}
          tabIndex={-1}
        />
        <Input
          className="col-span-2 px-2"
          value={row.sac_code}
          onChange={field('sac_code')}
          placeholder="SAC code"
          aria-label="SAC code"
          maxLength={20}
          tabIndex={-1}
        />
        <Input
          className="col-span-2 px-2"
          value={row.product_code}
          onChange={field('product_code')}
          placeholder="Code"
          aria-label="Product code"
          tabIndex={-1}
        />
      </div>
      {(along !== row.description.trim() || changes.length > 0 || source === 'kit' || source === 'extra') && (
        <div className="flex flex-wrap items-center gap-2 pl-[8.33%] text-xs">
          {source === 'kit' && (
            <span className="rounded bg-sky-50 px-1.5 py-0.5 font-medium text-sky-800 ring-1 ring-inset ring-sky-200">
              Kit: {row.origin?.kit_name ?? 'kit'}
            </span>
          )}
          {source === 'extra' && (
            <span className="rounded bg-sky-50 px-1.5 py-0.5 font-medium text-sky-800 ring-1 ring-inset ring-sky-200">
              Extra, charged separately
            </span>
          )}
          {changes.length > 0 && (
            <span
              className="rounded bg-amber-50 px-1.5 py-0.5 font-medium text-amber-800 ring-1 ring-inset ring-amber-200"
              title={`Differs from the default: ${changes.join(', ')}`}
            >
              changed
            </span>
          )}
          {along !== row.description.trim() && (
            <span className="text-slate-600">
              Prints as: <span className="text-slate-800">{along}.</span>
            </span>
          )}
        </div>
      )}
      {isMain && (
        <>
          <ErrorBanner error={optionsError} />
          <LineAccessories
            row={row}
            options={options}
            extras={options ? extraChoices(options, partItems, row.rowId) : []}
            onChange={onChange}
            onAddExtra={onAddExtra}
            onRemoveExtra={onRemoveExtra}
          />
          {onApplyKit && onRescaleKit && kitPrompts && onDismissKitPrompt && (
            <KitPrompts
              row={row}
              options={options}
              prompts={kitPrompts}
              linked={linked}
              onApply={applyKitHere}
              onRescale={onRescaleKit}
              onDismiss={onDismissKitPrompt}
            />
          )}
        </>
      )}
      <details open={hasExtras} className="text-sm">
        <summary className="cursor-pointer select-none text-xs text-slate-500 hover:text-slate-700">
          Note, remark and locations{hasExtras ? '' : ' (optional)'}
        </summary>
        <div className="mt-2 grid grid-cols-12 gap-2">
          <Textarea
            className="col-span-12"
            value={row.note}
            onChange={field('note')}
            rows={2}
            maxLength={1000}
            placeholder='Note printed under the description as a yellow "Note: …" (e.g. Rs.1,200 towards rental + Rs.150 towards damages)'
            aria-label="Note"
          />
          <Textarea
            className="col-span-5"
            value={row.remark}
            onChange={field('remark')}
            rows={2}
            maxLength={1000}
            placeholder="Remark (Remark column; the same remark on consecutive lines prints as one merged cell)"
            aria-label="Remark"
          />
          <Input
            className="col-span-3"
            value={row.locations_title}
            onChange={field('locations_title')}
            maxLength={200}
            placeholder="Locations title, e.g. Locations of Amplifier:"
            aria-label="Locations title"
          />
          <Textarea
            className="col-span-4"
            value={row.locations}
            onChange={field('locations')}
            rows={2}
            placeholder={'One location per line, e.g.\nBasement 1 = 01 No.'}
            aria-label="Locations"
          />
        </div>
      </details>
    </div>
  )
}
