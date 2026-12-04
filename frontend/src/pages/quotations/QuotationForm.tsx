import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import type { ApiError } from '../../api/client'
import { TAX_TYPES, TAX_TYPE_LABELS, UNITS, type QuotationCategory, type TaxType } from '../../api/constants'
import { productsApi } from '../../api/products'
import { quotationsApi } from '../../api/quotations'
import { quotationTermsApi } from '../../api/quotationTerms'
import type { AttendeeOption, KitExpansion } from '../../api/types'
import { useAuth } from '../../auth/AuthContext'
import { Button, Card, ErrorBanner, Field, Input, Notice, Select, Textarea } from '../../components/ui'
import { applyKit, blankRateLines, linkedKits, rescaleKit, type LinkedKit } from '../../lib/accessoryForm'
import { blocksEnterSubmit } from '../../lib/formKeys'
import { dismissPrompt, emptyKitPrompts, offerKits, type KitPromptState } from '../../lib/kitPrompts'
import { formatDateTime, formatMoney } from '../../lib/format'
import { clearDraft, differs, loadDraft, saveDraft, type FormDraft } from '../../lib/formDraft'
import {
  applyValidity,
  effectiveDeposit,
  effectiveShowTax,
  emptyPart,
  MAX_VALIDITY_DAYS,
  orderedSubjects,
  partLetter,
  reviveFormValues,
  comparableValues,
  MAX_PARTS,
  SALE_TYPE_OPTIONS,
  validityError,
  type PartValues,
  type QuotationFormValues,
} from '../../lib/quotationForm'
import { computeOverall, computePartTotals } from '../../lib/totals'
import { useAsync } from '../../lib/useAsync'
import { MoneyRow, QuotationPartCard } from './QuotationPartCard'

export { DamageTable } from './QuotationPartCard'

/**
 * The quotation builder shared by the create and edit pages: the header and letter, then
 * one card per part (DD-014: Part A, Part B, …) and the overall summary.
 */
export function QuotationForm({
  enquiryId,
  requirement,
  initial,
  submitLabel,
  pending,
  error,
  onSubmit,
  onCancel,
  draftKey,
  draftBase = null,
}: {
  /** The enquiry quoted against: its contact person goes into the letter body (DD-012). */
  enquiryId: string
  /** The requirement text used in the letter body; the subject is used when it is empty. */
  requirement?: string | null
  initial: QuotationFormValues
  submitLabel: string
  pending: boolean
  error: ApiError | null
  onSubmit: (values: QuotationFormValues) => void
  onCancel: () => void
  /** DD-020: local draft key (lib/formDraft quotationDraftKey). The page clears it after a successful save. */
  draftKey: string
  /** DD-020: edit page: the quotation's updated_at, to warn when a draft is older than the saved copy. */
  draftBase?: string | null
}) {
  const [v, setV] = useState<QuotationFormValues>(initial)
  // DD-021: the Admin default of a new Rental part's deposit (auto / none).
  const formDefaults = useAsync(() => quotationsApi.formDefaults(), [])
  const depositDefault = formDefaults.data?.rental_deposit_default ?? 'auto'
  // DD-020: what the form opened with (the pages rebuild `initial` on every render).
  const [baseline] = useState(() => comparableValues(initial))

  // ---- DD-020: never lose a dirty form (expired session, closed tab) --------------------
  const { user } = useAuth()
  const userId = user?.user_id ?? ''
  const [found, setFound] = useState<FormDraft<QuotationFormValues> | null>(() => {
    if (!userId) return null
    const draft = loadDraft<QuotationFormValues>(window.localStorage, userId, draftKey)
    return draft && differs(comparableValues(draft.values), baseline) ? draft : null
  })
  // Only changes the user makes count: auto-fill on open (letter body, scope) is not "dirty".
  const [touched, setTouched] = useState(false)
  const markTouched = () => {
    if (!touched) setTouched(true)
  }
  const dirty = touched && differs(comparableValues(v), baseline)
  useEffect(() => {
    if (!dirty || !userId || found) return
    const timer = window.setTimeout(() => saveDraft(window.localStorage, userId, draftKey, v, draftBase), 1000)
    return () => window.clearTimeout(timer)
  }, [dirty, v, userId, draftKey, draftBase, found])
  useEffect(() => {
    if (!dirty) return
    const warn = (ev: BeforeUnloadEvent) => {
      saveDraft(window.localStorage, userId, draftKey, v, draftBase)
      ev.preventDefault()
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty, v, userId, draftKey, draftBase])

  function restoreDraft() {
    if (!found) return
    setV(reviveFormValues(found.values))
    setTouched(true)
    setFound(null)
  }
  function discardDraft() {
    clearDraft(window.localStorage, userId, draftKey)
    setFound(null)
  }
  function cancel() {
    if (dirty && !window.confirm('Discard unsaved changes?')) return
    if (userId) clearDraft(window.localStorage, userId, draftKey)
    onCancel()
  }
  const set = <K extends keyof QuotationFormValues>(key: K, value: QuotationFormValues[K]) =>
    setV((current) => ({ ...current, [key]: value }))

  // Shared by every part. The pickers degrade to free text if categories cannot be loaded.
  const categories = useAsync(() => productsApi.categories(), [])
  const termOptions = useAsync(() => quotationTermsApi.options(), [])
  const notePresets = useAsync(() => quotationsApi.partNotePresets(), [])
  // DD-016 rule 4: Admin-managed starting subjects. The subject stays editable after picking one.
  const subjectTemplates = useAsync(() => quotationTermsApi.subjectTemplates(), [])

  // ---- Parts (DD-014) ----------------------------------------------------------------
  const updatePart = (key: string) => (update: (p: PartValues) => PartValues) =>
    setV((current) => ({ ...current, parts: current.parts.map((p) => (p.key === key ? update(p) : p)) }))
  const movePart = (index: number, delta: -1 | 1) =>
    setV((current) => {
      const parts = [...current.parts]
      const [moved] = parts.splice(index, 1)
      parts.splice(index + delta, 0, moved)
      return { ...current, parts }
    })
  const removePart = (key: string) => setV((current) => ({ ...current, parts: current.parts.filter((p) => p.key !== key) }))
  const [newPart, setNewPart] = useState<{ category: QuotationCategory | ''; title: string }>({ category: '', title: '' })
  const addPart = () => {
    if (!newPart.category) return
    setV((current) => ({ ...current, parts: [...current.parts, emptyPart(newPart.category, newPart.title.trim())] }))
    setNewPart({ category: '', title: '' })
  }

  // ---- Kits (DD-015, 6c) ---------------------------------------------------------------
  const kits = linkedKits(v.parts)
  const addKit = (expansion: KitExpansion, linkKey: string) =>
    setV((current) => ({ ...current, parts: applyKit(current.parts, expansion, linkKey) }))
  const rescale = (kit: LinkedKit, units: number) =>
    setV((current) => ({ ...current, parts: rescaleKit(current.parts, kit.linkKey, kit.kitId, units) }))
  // 6d: offered / dismissed kit prompts, keyed by the main line's link key (never by row position).
  const [kitPromptState, setKitPromptState] = useState<KitPromptState>(emptyKitPrompts)
  const offerLineKits = (linkKey: string) => setKitPromptState((s) => offerKits(s, linkKey))
  const dismissKitPrompt = (key: string) => setKitPromptState((s) => dismissPrompt(s, key))
  const blankRates = blankRateLines(v.parts)

  const multi = v.parts.length > 1
  const partTotals = v.parts.map((p) =>
    computePartTotals({
      items: p.items,
      freight: p.freight,
      taxPercent: p.taxPercent,
      securityDeposit: String(effectiveDeposit(p, depositDefault)),
    }),
  )
  const overall = computeOverall(partTotals)

  // ---- Letter body (DD-012) -----------------------------------------------------------
  const attendeeOptions = useAsync(() => quotationsApi.attendeeOptions(), [])
  const [bodyError, setBodyError] = useState<ApiError | null>(null)
  const [bodyLoading, setBodyLoading] = useState(false)
  const bodyRequest = useRef(0)

  /**
   * Replace the letter body with the generated wording for these attendees. 6d: a
   * multi-part quotation leaves out "We have pleasure …"; with `useDefault` an empty
   * attendee list becomes the sender (never an Admin).
   */
  async function fillBody(attendees: string[], subject: string, partCount: number, useDefault = false) {
    if (!enquiryId) return
    const request = ++bodyRequest.current
    setBodyLoading(true)
    try {
      const { body_text, default_attendee_id } = await quotationsApi.bodyPreview({
        enquiry_id: enquiryId,
        attendees,
        requirement: requirement || null,
        subject: subject.trim() || undefined,
        part_count: partCount,
      })
      if (request !== bodyRequest.current) return
      setBodyError(null)
      setV((current) => ({
        ...current,
        bodyText: body_text,
        bodyEdited: false,
        attendees:
          useDefault && !current.attendees.length && default_attendee_id ? [default_attendee_id] : current.attendees,
      }))
    } catch (err) {
      if (request === bodyRequest.current) setBodyError(err as ApiError)
    } finally {
      if (request === bodyRequest.current) setBodyLoading(false)
    }
  }

  // A new quotation opens with its letter body (DD-012) already generated.
  const initialFill = useRef(false)
  useEffect(() => {
    if (initialFill.current) return
    initialFill.current = true
    // Deferred so the fetch never sets state synchronously inside the effect.
    if (!initial.bodyEdited && !initial.bodyText.trim())
      queueMicrotask(() => void fillBody(initial.attendees, initial.subject, initial.parts.length, true))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, on mount
  }, [])

  function changeAttendees(attendees: string[]) {
    set('attendees', attendees)
    if (!v.bodyEdited) void fillBody(attendees, v.subject, v.parts.length)
  }

  function regenerateBody() {
    if (v.bodyEdited && !window.confirm('Replace the edited letter body with the generated wording?')) return
    void fillBody(v.attendees, v.subject, v.parts.length)
  }

  // 6d: going from one part to several (or back) changes the closing line of a generated body.
  const lastMulti = useRef(multi)
  useEffect(() => {
    if (lastMulti.current === multi) return
    lastMulti.current = multi
    if (!v.bodyEdited) queueMicrotask(() => void fillBody(v.attendees, v.subject, v.parts.length))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- keyed on single / multi part only
  }, [multi])

  /** 6d: the validity days also go into every part's validity clause. */
  const changeValidity = (validity: string) =>
    setV((current) => ({
      ...current,
      validity,
      parts: current.parts.map((p) => ({ ...p, terms: applyValidity(p.terms, validity) })),
    }))

  function pickSubject(subject: string) {
    if (!subject) return
    set('subject', subject)
    // With no enquiry requirement, the body quotes the subject: refresh it.
    if (!v.bodyEdited && !requirement) void fillBody(v.attendees, subject, v.parts.length)
  }

  const validityProblem = validityError(v.validity)

  function submit(ev: FormEvent) {
    ev.preventDefault()
    if (v.parts.some((p) => !p.category) || validityProblem) return
    // DD-020: keep a copy first, so a 401 on Save never loses the form.
    if (dirty && userId) saveDraft(window.localStorage, userId, draftKey, v, draftBase)
    onSubmit(v)
  }

  // Phase 4c: Enter never submits from an input; only the Save button does. Comboboxes
  // handle their own Enter first, textareas keep new lines and buttons keep their click.
  function blockEnterSubmit(ev: KeyboardEvent<HTMLFormElement>) {
    if (blocksEnterSubmit(ev.target as HTMLInputElement, ev.key, ev.nativeEvent.isComposing)) ev.preventDefault()
  }

  return (
    <form
      onSubmit={submit}
      onKeyDown={blockEnterSubmit}
      onInputCapture={markTouched}
      onChangeCapture={markTouched}
      onClickCapture={markTouched}
      className="space-y-6"
    >
      {found && (
        <Notice tone="warning">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>
              Unsaved changes from {formatDateTime(new Date(found.savedAt).toISOString())} were found on this device.
              {found.base && draftBase && found.base !== draftBase
                ? ' The quotation was saved since: restoring and saving will replace those changes.'
                : ''}
            </span>
            <span className="flex gap-2">
              <Button variant="secondary" size="sm" onClick={discardDraft}>
                Discard
              </Button>
              <Button size="sm" onClick={restoreDraft}>
                Restore
              </Button>
            </span>
          </div>
        </Notice>
      )}
      <fieldset disabled={!!found} className="m-0 min-w-0 space-y-6 border-0 p-0">
      <ErrorBanner error={error} />
      <datalist id="quotation-units">
        {UNITS.map((u) => (
          <option key={u} value={u} />
        ))}
      </datalist>
      <Card title="Header">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <Field label="Subject template" hint="Fills the subject below; you can still edit it." className="md:col-span-2">
            <Select
              value=""
              onChange={(ev) => pickSubject(ev.target.value)}
              options={orderedSubjects(subjectTemplates.data ?? [], v.parts[0]?.category).map((t) => t.subject_text)}
              placeholder={subjectTemplates.data?.length ? 'Pick a subject…' : 'No subject templates'}
              disabled={!subjectTemplates.data?.length}
            />
          </Field>
          <Field label="Validity (days)" required error={validityProblem}>
            <Input
              type="number"
              min="1"
              max={MAX_VALIDITY_DAYS}
              value={v.validity}
              onChange={(ev) => changeValidity(ev.target.value)}
              required
            />
          </Field>
          <Field label="Tax type" hint="GST prints CGST + SGST; IGST one row. Applies to every part.">
            <Select
              value={v.taxType}
              onChange={(ev) => set('taxType', ev.target.value as TaxType)}
              options={TAX_TYPES.map((t) => ({ value: t, label: TAX_TYPE_LABELS[t] }))}
            />
          </Field>
          <Field label="Subject" required className="md:col-span-4">
            <Input
              value={v.subject}
              onChange={(ev) => set('subject', ev.target.value)}
              // With no enquiry requirement, the body quotes the subject: refresh it once typed.
              onBlur={() => !v.bodyEdited && !requirement && void fillBody(v.attendees, v.subject, v.parts.length)}
              required
              maxLength={1000}
              autoFocus
            />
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
        {multi && (
          <p className="mt-3 text-xs text-slate-500">
            With several parts the PDF lists them after the letter: {v.parts.map((_, i) => `Part ${partLetter(i)}`).join(', ')}.
          </p>
        )}
      </Card>

      <ErrorBanner error={categories.error ?? termOptions.error} />
      {v.parts.map((part, i) => (
        <QuotationPartCard
          key={part.key}
          depositDefault={depositDefault}
          part={part}
          index={i}
          count={v.parts.length}
          enquiryId={enquiryId}
          categories={categories.data ?? []}
          termOptions={termOptions.data ?? undefined}
          notePresets={notePresets.data ?? {}}
          onChange={updatePart(part.key)}
          onMove={(delta) => movePart(i, delta)}
          onRemove={() => removePart(part.key)}
          linkedKits={kits}
          onApplyKit={addKit}
          onRescaleKit={rescale}
          kitPrompts={kitPromptState}
          validityDays={v.validity}
          onOfferKits={offerLineKits}
          onDismissKitPrompt={dismissKitPrompt}
        />
      ))}

      <div className="flex flex-wrap items-end gap-3 rounded-lg border border-dashed border-slate-300 p-4">
        <Field label={`Add Part ${partLetter(v.parts.length)}`} className="w-48">
          <Select
            value={newPart.category}
            onChange={(ev) => setNewPart({ ...newPart, category: ev.target.value as QuotationCategory })}
            options={SALE_TYPE_OPTIONS}
            placeholder="Sale type…"
            aria-label="New part sale type"
          />
        </Field>
        <Field label="Title" className="min-w-64 flex-1">
          <Input
            value={newPart.title}
            onChange={(ev) => setNewPart({ ...newPart, title: ev.target.value })}
            maxLength={500}
            placeholder="e.g. Rental offer for Walkie-talkie & Amplifier of Public Mobile Radio Trunking System"
          />
        </Field>
        <Button variant="secondary" onClick={addPart} disabled={!newPart.category || v.parts.length >= MAX_PARTS}>
          + Add part
        </Button>
      </div>

      {multi && (
        <Card title="Summary">
          <dl className="ml-auto w-full space-y-1 text-sm md:w-96">
            {v.parts.map((p, i) => (
              <div key={p.key} className="flex justify-between text-slate-600">
                <dt>
                  Part {partLetter(i)}
                  {p.title.trim() ? ` · ${p.title.trim()}` : ` · ${p.category || 'no sale type'}`}
                  {!effectiveShowTax(p, multi) && <span className="text-xs text-slate-400"> (GST not printed)</span>}
                </dt>
                <dd className="tabular-nums text-slate-900">{formatMoney(partTotals[i].total)}</dd>
              </div>
            ))}
            <div className="border-t border-slate-200 pt-2" />
            <MoneyRow label="Total Basic Amount" value={overall.basic} />
            <MoneyRow label={`${v.taxType}`} value={overall.tax} />
            {overall.deposit > 0 && <MoneyRow label="Refundable Security Deposit (no GST)" value={overall.deposit} />}
            <div className="flex justify-between border-t border-slate-200 pt-2 text-base font-semibold text-slate-900">
              <dt>Quotation total</dt>
              <dd className="tabular-nums">{formatMoney(overall.total)}</dd>
            </div>
            <p className="text-xs text-slate-500">Approval rules use this overall total. Preview; the server calculates the saved totals.</p>
          </dl>
        </Card>
      )}

      {blankRates.length > 0 && (
        <p role="status" className="rounded-md border border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-800">
          Rate is blank on {blankRates.join(', ')}. You can save the draft, but Submit for approval stays blocked until
          every rate is entered.
        </p>
      )}
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={cancel}>
          Cancel
        </Button>
        <Button type="submit" loading={pending}>
          {submitLabel}
        </Button>
      </div>
      </fieldset>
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
