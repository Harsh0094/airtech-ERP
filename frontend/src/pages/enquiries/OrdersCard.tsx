import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ORDER_STAGE_STATUSES, PURCHASE_DOCUMENT_TYPES, type PurchaseDocumentType } from '../../api/constants'
import { ordersApi } from '../../api/orders'
import { quotationsApi } from '../../api/quotations'
import type { Enquiry, PurchaseDocument, Quotation, Sor, SorItemIn } from '../../api/types'
import { useAuth } from '../../auth/AuthContext'
import {
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  Field,
  Input,
  Loading,
  Modal,
  Notice,
  Select,
  StatusBadge,
  Table,
  Td,
  Textarea,
  Th,
} from '../../components/ui'
import { describeLocalInput, formatDate, formatDateTime, formatMoney, toNumber, todayIso } from '../../lib/format'
import { sorItemsFromQuotation } from '../../lib/quotation'
import { canCreateOrders } from '../../lib/role'
import { useAction, useAsync } from '../../lib/useAsync'
import {
  dateNotAfter,
  dateNotBefore,
  hasErrors,
  nonNegativeNumber,
  positiveNumber,
  required,
  type Errors,
} from '../../lib/validate'

/** PO/WO registration and SOR creation for a won enquiry (PRD §12–13). */
export function OrdersCard({ enquiry, onChanged }: { enquiry: Enquiry; onChanged: () => void }) {
  const { user } = useAuth()
  const id = enquiry.enquiry_id
  const data = useAsync(
    async () => {
      const [docs, sors, quotes] = await Promise.all([
        ordersApi.purchaseDocuments(id),
        ordersApi.sors({ enquiry_id: id }),
        quotationsApi.list({ enquiry_id: id, status: 'Won' }),
      ])
      return { docs, sors, wonQuote: quotes[0] ?? null }
    },
    [id, enquiry.status],
  )
  const [registering, setRegistering] = useState(false)
  const [creatingSor, setCreatingSor] = useState<{ previous?: Sor } | null>(null)

  const inOrderStage = ORDER_STAGE_STATUSES.includes(enquiry.status)
  if (!inOrderStage && !data.data?.docs.length && !data.data?.sors.length) return null

  const canWrite = canCreateOrders(user?.role)
  const docs = data.data?.docs ?? []
  const sors = data.data?.sors ?? []
  const wonQuote = data.data?.wonQuote ?? null
  const activeSor = sors.find((s) => s.status !== 'Rejected')
  const rejected = sors.filter((s) => s.status === 'Rejected')
  // A corrected SOR links to the most recent rejection that has not been superseded.
  const latestRejected = rejected.find((r) => !sors.some((s) => s.payload.previous_sor_id === r.record_id))

  const changed = () => {
    void data.reload()
    onChanged()
  }

  return (
    <Card title="PO / WO and Sales Order Request">
      {data.error && <ErrorBanner error={data.error} className="mb-4" />}
      {data.loading && !data.data ? (
        <Loading />
      ) : (
        <div className="space-y-6">
          {!wonQuote && <Notice tone="warning">No Won quotation found for this enquiry. Mark the customer outcome on a quotation first.</Notice>}

          <section>
            <div className="mb-2 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-800">Purchase / work orders</h3>
              {canWrite && wonQuote && (
                <Button size="sm" variant="secondary" onClick={() => setRegistering(true)}>
                  + Register PO/WO
                </Button>
              )}
            </div>
            {docs.length === 0 ? (
              <EmptyState title="No PO/WO registered" />
            ) : (
              <Table>
                <thead>
                  <tr>
                    <Th>Type</Th>
                    <Th>Number</Th>
                    <Th>Date</Th>
                    <Th align="right">Amount</Th>
                    <Th>Status</Th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {docs.map((d) => (
                    <tr key={d.record_id}>
                      <Td>{d.payload.document_type}</Td>
                      <Td className="font-medium text-slate-900">{d.payload.document_number}</Td>
                      <Td>{formatDate(d.payload.document_date)}</Td>
                      <Td align="right">
                        {d.payload.amount != null ? formatMoney(d.payload.amount) : '—'}
                        {d.payload.amount_check?.status === 'mismatch' && (
                          <div className="text-xs font-medium text-amber-700" title={d.payload.amount_check.warning ?? undefined}>
                            Differs from quotation by {formatMoney(d.payload.amount_check.difference)}
                          </div>
                        )}
                      </Td>
                      <Td>
                        <StatusBadge status={d.status} />
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            )}
          </section>

          <section>
            <div className="mb-2 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-800">Sales Order Requests</h3>
              {canWrite && wonQuote && docs.length > 0 && !activeSor && (
                <Button size="sm" onClick={() => setCreatingSor({ previous: latestRejected })}>
                  {latestRejected ? 'Create corrected SOR' : '+ Create SOR'}
                </Button>
              )}
            </div>
            {latestRejected && !activeSor && <RejectionNotice sor={latestRejected} />}
            {sors.length === 0 ? (
              <EmptyState title="No SOR yet">{docs.length === 0 ? 'Register the PO/WO first.' : null}</EmptyState>
            ) : (
              <Table>
                <thead>
                  <tr>
                    <Th>SOR</Th>
                    <Th>Status</Th>
                    <Th>Items</Th>
                    <Th>Created</Th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {sors.map((s) => (
                    <tr key={s.record_id}>
                      <Td>
                        <Link to={`/sor/${s.record_id}`} className="font-medium text-indigo-600 hover:underline">
                          {s.payload.sor_number}
                        </Link>
                        {s.payload.previous_sor_id && <div className="text-xs text-slate-500">Correction of a rejected SOR</div>}
                      </Td>
                      <Td>
                        <StatusBadge status={s.status} />
                      </Td>
                      <Td>{s.payload.items.length}</Td>
                      <Td>{formatDateTime(s.created_at)}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            )}
          </section>
        </div>
      )}

      {registering && wonQuote && (
        <RegisterPurchaseDocModal
          enquiry={enquiry}
          quotation={wonQuote}
          onClose={() => setRegistering(false)}
          onSaved={() => {
            setRegistering(false)
            changed()
          }}
        />
      )}
      {creatingSor && wonQuote && (
        <CreateSorModal
          enquiry={enquiry}
          quotation={wonQuote}
          documents={docs}
          previous={creatingSor.previous}
          onClose={() => setCreatingSor(null)}
          onSaved={() => {
            setCreatingSor(null)
            changed()
          }}
        />
      )}
    </Card>
  )
}

function RejectionNotice({ sor }: { sor: Sor }) {
  const review = sor.payload.review_history.at(-1)
  if (!review) return null
  const names = review.affected_items.map((id) => sor.payload.items.find((i) => i.item_id === id)?.description ?? id)
  return (
    <div className="mb-3 rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
      <p className="font-medium">
        {sor.payload.sor_number} was rejected by Store — {review.rejection_category}
      </p>
      <p className="mt-1 whitespace-pre-wrap">{review.remarks}</p>
      {names.length > 0 && <p className="mt-1 text-xs">Affected items: {names.join(', ')}</p>}
    </div>
  )
}

function RegisterPurchaseDocModal({
  enquiry,
  quotation,
  onClose,
  onSaved,
}: {
  enquiry: Enquiry
  quotation: Quotation
  onClose: () => void
  onSaved: () => void
}) {
  const [type, setType] = useState<PurchaseDocumentType>('PO')
  const [number, setNumber] = useState('')
  const [date, setDate] = useState(todayIso())
  const [amount, setAmount] = useState(String(quotation.total_amount ?? ''))
  const [notes, setNotes] = useState('')
  const [errors, setErrors] = useState<Errors<'number' | 'date' | 'amount'>>({})
  const { pending, error, run } = useAction()
  // F12: warn (never block) when the PO/WO amount differs from the quotation total.
  const difference = amount.trim() !== '' ? toNumber(amount) - toNumber(quotation.total_amount) : 0
  const mismatch = amount.trim() !== '' && Math.abs(difference) >= 0.005

  async function submit() {
    const found = {
      number: required(number, 'Enter the PO/WO number'),
      date: dateNotAfter(date, todayIso(), 'The document date cannot be in the future'),
      amount: amount.trim() ? nonNegativeNumber(amount) : undefined,
    }
    setErrors(found)
    if (hasErrors(found)) return
    const saved = await run(() =>
      ordersApi.registerPurchaseDocument({
        enquiry_id: enquiry.enquiry_id,
        quotation_id: quotation.quotation_id,
        document_type: type,
        document_number: number.trim(),
        document_date: date || undefined,
        amount: amount.trim() || undefined,
        notes: notes.trim() || undefined,
      }),
    )
    if (saved) onSaved()
  }

  return (
    <Modal
      open
      title="Register PO / WO"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} loading={pending}>
            Register
          </Button>
        </>
      }
    >
      <p className="text-sm text-slate-600">
        Against quotation <span className="font-medium text-slate-900">{quotation.quotation_number}</span> (
        {formatMoney(quotation.total_amount)})
      </p>
      <ErrorBanner error={error} />
      <div className="grid grid-cols-2 gap-4">
        <Field label="Document type" required>
          <Select value={type} onChange={(e) => setType(e.target.value as PurchaseDocumentType)} options={PURCHASE_DOCUMENT_TYPES} />
        </Field>
        <Field label="Document number" required error={errors.number}>
          <Input value={number} onChange={(e) => setNumber(e.target.value)} maxLength={120} autoFocus />
        </Field>
        <Field label="Document date" error={errors.date} hint={describeLocalInput(date) || 'The date printed on the PO/WO.'}>
          <Input type="date" value={date} max={todayIso()} onChange={(e) => setDate(e.target.value)} />
        </Field>
        <Field
          label="Amount (₹)"
          error={errors.amount}
          warning={
            mismatch
              ? `Differs from the quotation total ${formatMoney(quotation.total_amount)} by ${formatMoney(difference)}. Check it before registering.`
              : null
          }
          hint="Total incl. freight and GST, as on the PO/WO."
          className="col-span-2"
        >
          <Input type="number" min="0" step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} />
        </Field>
        <Field label="Notes" className="col-span-2">
          <Textarea value={notes} onChange={(e) => setNotes(e.target.value)} rows={2} />
        </Field>
      </div>
    </Modal>
  )
}

interface ItemRow {
  description: string
  product_code: string
  quantity: string
  unit: string
  rate: string
  /** DD-014: the quotation part the line came from ("Part B"), '' for a single-part quotation. */
  part: string
}


function CreateSorModal({
  enquiry,
  quotation,
  documents,
  previous,
  onClose,
  onSaved,
}: {
  enquiry: Enquiry
  quotation: Quotation
  documents: PurchaseDocument[]
  previous?: Sor
  onClose: () => void
  onSaved: () => void
}) {
  const [documentId, setDocumentId] = useState(documents[0]?.record_id ?? '')
  // A corrected SOR starts from the rejected SOR's items; a first SOR from the won quotation.
  const source: SorItemIn[] = previous ? previous.payload.items : sorItemsFromQuotation(quotation)
  const [items, setItems] = useState<ItemRow[]>(() =>
    source.map((i) => ({
      description: i.description,
      product_code: i.product_code ?? '',
      quantity: String(i.quantity),
      unit: i.unit ?? 'Nos',
      rate: String(i.rate),
      part: i.part ?? '',
    })),
  )
  const [notes, setNotes] = useState(previous?.payload.notes ?? '')
  // F11: delivery date has no default (it must be chosen), the address starts from the enquiry's site
  // address (else the billing address), and payment terms from the quotation's payment term.
  const [deliveryDate, setDeliveryDate] = useState(previous?.payload.delivery_date ?? '')
  const [deliveryAddress, setDeliveryAddress] = useState(
    previous?.payload.delivery_address ??
      ([enquiry.site_name, enquiry.site_address].filter(Boolean).join(', ') || enquiry.address || ''),
  )
  const [paymentTerms, setPaymentTerms] = useState(
    previous?.payload.payment_terms ?? quotation.terms.find((t) => /payment/i.test(t)) ?? '',
  )
  const [errors, setErrors] = useState<Errors<'documentId' | 'deliveryDate' | 'deliveryAddress' | 'items'>>({})
  const { pending, error, run } = useAction()

  const update = (index: number, key: keyof ItemRow, value: string) =>
    setItems((rows) => rows.map((r, i) => (i === index ? { ...r, [key]: value } : r)))

  const basicValue = items.reduce((sum, r) => sum + toNumber(r.quantity) * toNumber(r.rate), 0)

  function itemProblem() {
    if (items.length === 0) return 'Add at least one item'
    for (const [index, row] of items.entries()) {
      const problem =
        required(row.description, 'needs a description') ??
        positiveNumber(row.quantity, 'needs a quantity above 0') ??
        nonNegativeNumber(row.rate, 'needs a rate of 0 or more')
      if (problem) return `Item ${index + 1} ${problem === 'Required' ? 'needs a rate' : problem}`
    }
    return undefined
  }

  async function submit() {
    const found = {
      documentId: required(documentId, 'Choose the PO/WO'),
      deliveryDate:
        required(deliveryDate, 'Choose the delivery date') ??
        dateNotBefore(deliveryDate, todayIso(), 'The delivery date cannot be in the past'),
      deliveryAddress: required(deliveryAddress, 'Enter the delivery address'),
      items: itemProblem(),
    }
    setErrors(found)
    if (hasErrors(found)) return
    const saved = await run(() =>
      ordersApi.createSor({
        enquiry_id: enquiry.enquiry_id,
        purchase_document_id: documentId,
        quotation_id: quotation.quotation_id,
        previous_sor_id: previous?.record_id,
        notes: notes.trim() || undefined,
        delivery_date: deliveryDate,
        delivery_address: deliveryAddress.trim(),
        payment_terms: paymentTerms.trim() || undefined,
        items: items.map((r) => ({
          description: r.description.trim(),
          product_code: r.product_code.trim() || null,
          quantity: r.quantity,
          unit: r.unit.trim() || 'Nos',
          rate: r.rate,
          part: r.part || null,
        })),
      }),
    )
    if (saved) onSaved()
  }

  return (
    <Modal
      open
      wide
      title={previous ? `Corrected SOR (replaces ${previous.payload.sor_number})` : 'Create Sales Order Request'}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} loading={pending}>
            Submit to Store
          </Button>
        </>
      }
    >
      {previous && <RejectionNotice sor={previous} />}
      <ErrorBanner error={error} />
      <Field label="PO / WO" required error={errors.documentId}>
        <Select
          value={documentId}
          onChange={(e) => setDocumentId(e.target.value)}
          options={documents.map((d) => ({
            value: d.record_id,
            label: `${d.payload.document_type} ${d.payload.document_number}`,
          }))}
        />
      </Field>
      <div>
        <div className="mb-1 flex items-center justify-between">
          <span className="text-sm font-medium text-slate-700">Items</span>
          <Button
            size="sm"
            variant="ghost"
            onClick={() =>
              setItems((rows) => [...rows, { description: '', product_code: '', quantity: '1', unit: 'Nos', rate: '0', part: '' }])
            }
          >
            + Add item
          </Button>
        </div>
        <div className="space-y-2">
          {items.map((row, i) => (
            <div key={i} className="grid grid-cols-12 gap-2">
              <div className="col-span-5">
                {row.part && <span className="mb-0.5 block text-xs font-semibold text-slate-500">{row.part}</span>}
                <Input
                  placeholder="Description"
                  value={row.description}
                  onChange={(e) => update(i, 'description', e.target.value)}
                />
              </div>
              <Input
                className="col-span-2"
                type="number"
                min="0"
                step="any"
                placeholder="Qty"
                value={row.quantity}
                onChange={(e) => update(i, 'quantity', e.target.value)}
              />
              <Input className="col-span-1 px-2" placeholder="Unit" value={row.unit} onChange={(e) => update(i, 'unit', e.target.value)} />
              <Input
                className="col-span-3"
                type="number"
                min="0"
                step="0.01"
                placeholder="Rate"
                value={row.rate}
                onChange={(e) => update(i, 'rate', e.target.value)}
              />
              <Button
                variant="ghost"
                className="col-span-1"
                aria-label="Remove item"
                onClick={() => setItems((rows) => rows.filter((_, j) => j !== i))}
              >
                ✕
              </Button>
            </div>
          ))}
        </div>
        {errors.items && <p className="mt-1 text-xs font-medium text-rose-700">{errors.items}</p>}
        <p className="mt-1 text-xs text-slate-500">
          Pre-filled from {previous ? 'the rejected SOR' : `quotation ${quotation.quotation_number}`}. Items value (basic):{' '}
          <span className="font-medium text-slate-700">{formatMoney(basicValue)}</span> · Quotation total incl. freight and GST:{' '}
          <span className="font-medium text-slate-700">{formatMoney(quotation.total_amount)}</span>
        </p>
      </div>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field label="Delivery date" required error={errors.deliveryDate} hint={describeLocalInput(deliveryDate)}>
          <Input type="date" value={deliveryDate} min={todayIso()} onChange={(e) => setDeliveryDate(e.target.value)} />
        </Field>
        <Field label="Payment terms">
          <Input value={paymentTerms} onChange={(e) => setPaymentTerms(e.target.value)} maxLength={500} />
        </Field>
        <Field label="Delivery address" required error={errors.deliveryAddress} className="sm:col-span-2">
          <Textarea value={deliveryAddress} onChange={(e) => setDeliveryAddress(e.target.value)} rows={2} maxLength={500} />
        </Field>
      </div>
      <Field label="Notes for Store">
        <Textarea value={notes} onChange={(e) => setNotes(e.target.value)} rows={3} />
      </Field>
    </Modal>
  )
}
