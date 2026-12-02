import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ApiError } from '../../api/client'
import { ordersApi } from '../../api/orders'
import type { Sor } from '../../api/types'
import { useAuth } from '../../auth/AuthContext'
import { Timeline } from '../../components/Timeline'
import {
  Button,
  Card,
  DescriptionList,
  EmptyState,
  ErrorBanner,
  Field,
  Input,
  Loading,
  Modal,
  Notice,
  PageHeader,
  StatusBadge,
  Table,
  Td,
  Textarea,
  Th,
} from '../../components/ui'
import {
  daysSince,
  describeLocalInput,
  formatDate,
  formatDateTime,
  formatMoney,
  formatQty,
  toNumber,
  todayIso,
} from '../../lib/format'
import { sorProgress } from '../../lib/quantities'
import { canReviewSor, isStore } from '../../lib/role'
import { useAction, useAsync } from '../../lib/useAsync'
import { useUserNames } from '../../lib/useUserNames'
import { dateNotAfter, hasErrors, required, type Errors } from '../../lib/validate'

const ACTION_LABELS: Record<string, string> = {
  created: 'SOR submitted',
  sor_reviewed: 'Reviewed by Store',
  delivery_recorded: 'Delivery recorded',
  order_progress_updated: 'Progress updated',
}

/** One SOR: Store review (full approval or rejection) and delivery recording (PRD §13–16). */
export function SorDetailPage() {
  const { id = '' } = useParams()
  const { user } = useAuth()
  const nameOf = useUserNames()
  const sorQ = useAsync(() => ordersApi.sor(id), [id])
  const audit = useAsync(() => ordersApi.history(id), [id])
  const [dialog, setDialog] = useState<'approve' | 'reject' | null>(null)
  const [flash, setFlash] = useState<string | null>(null)

  if (sorQ.loading && !sorQ.data) return <Loading />
  if (sorQ.error) return <ErrorBanner error={sorQ.error} />
  if (!sorQ.data) return <ErrorBanner error={new ApiError(404, 'SOR not found')} />
  const sor = sorQ.data
  const store = canReviewSor(user?.role)
  const progress = sorProgress(sor)
  const deliverable = sor.status === 'Approved' || sor.status === 'Partially Delivered'
  const showProgress = deliverable || sor.status === 'Delivered'
  // F12: the SOR lists items at their basic rate; the quotation total adds freight and GST.
  const basicValue = sor.payload.items.reduce((sum, i) => sum + toNumber(i.quantity) * toNumber(i.rate), 0)
  const totals = sor.payload.quotation_totals

  const updated = (next: Sor, message: string) => {
    sorQ.setData({ ...next, created_by_name: next.created_by_name ?? sor.created_by_name })
    void audit.reload()
    setDialog(null)
    setFlash(message)
  }

  return (
    <>
      <PageHeader
        title={
          <span className="flex items-center gap-3">
            {sor.payload.sor_number} <StatusBadge status={sor.status} />
          </span>
        }
        subtitle={
          <>
            {isStore(user?.role) ? (
              <Link to="/store/sor" className="text-indigo-600 hover:underline">
                SOR review
              </Link>
            ) : (
              <Link to={`/enquiries/${sor.payload.enquiry_id}`} className="text-indigo-600 hover:underline">
                Back to enquiry
              </Link>
            )}{' '}
            · submitted {formatDateTime(sor.created_at)} by {nameOf(sor.created_by, sor.created_by_name)} · {daysSince(sor.created_at)} days old
          </>
        }
        actions={
          store &&
          sor.status === 'Pending Review' && (
            <>
              <Button variant="danger" onClick={() => setDialog('reject')}>
                Reject
              </Button>
              <Button variant="success" onClick={() => setDialog('approve')}>
                Approve
              </Button>
            </>
          )
        }
      />

      <div className="space-y-4">
        {flash && <Notice tone="success">{flash}</Notice>}
        {sor.payload.previous_sor_id && (
          <Notice>
            This SOR corrects an earlier rejected SOR.{' '}
            <Link to={`/sor/${sor.payload.previous_sor_id}`} className="font-medium underline">
              View the rejected SOR
            </Link>
          </Notice>
        )}
      </div>

      <div className="mt-4 grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          <Card title="Order details">
            <DescriptionList
              items={[
                { label: 'Delivery date', value: formatDate(sor.payload.delivery_date) },
                { label: 'Payment terms', value: sor.payload.payment_terms },
                {
                  label: 'Delivery address',
                  value: sor.payload.delivery_address ? (
                    <span className="whitespace-pre-wrap">{sor.payload.delivery_address}</span>
                  ) : null,
                },
                { label: 'Items value (basic)', value: formatMoney(basicValue) },
                {
                  label: 'Quotation total (incl. freight & GST)',
                  value: totals?.total_amount ? `${formatMoney(totals.total_amount)} · ${totals.quotation_number}` : null,
                },
                {
                  label: 'PO/WO amount',
                  value: sor.payload.purchase_document_amount != null ? formatMoney(sor.payload.purchase_document_amount) : null,
                },
              ]}
            />
            {totals?.total_amount && (
              <p className="mt-3 text-xs text-slate-500">
                Basic {formatMoney(totals.subtotal)} + freight {formatMoney(totals.freight)} + {formatQty(totals.tax_percent)}% GST{' '}
                {formatMoney(totals.tax_amount)}
                {toNumber(totals.security_deposit) > 0 ? ` + security deposit ${formatMoney(totals.security_deposit)}` : ''} ={' '}
                {formatMoney(totals.total_amount)}
              </p>
            )}
          </Card>

          <Card title={showProgress ? 'Items and delivery progress' : 'Items'} bodyClassName="p-0">
            <Table>
              <thead>
                <tr>
                  <Th>Item</Th>
                  <Th align="right">Rate</Th>
                  <Th align="right">Ordered</Th>
                  <Th align="right">Value</Th>
                  {showProgress && (
                    <>
                      <Th align="right">Delivered</Th>
                      <Th align="right">Remaining</Th>
                    </>
                  )}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {sor.payload.items.map((item, i) => {
                  const p = progress[i]
                  return (
                    <tr key={item.item_id}>
                      <Td>
                        {item.part && <div className="text-xs font-semibold text-slate-500">{item.part}</div>}
                        <div className="text-slate-900">{item.description}</div>
                        {item.product_code && <div className="text-xs text-slate-500">{item.product_code}</div>}
                      </Td>
                      <Td align="right">{formatMoney(item.rate)}</Td>
                      <Td align="right">
                        {formatQty(p.ordered)} {item.unit}
                      </Td>
                      <Td align="right">{formatMoney(toNumber(item.quantity) * toNumber(item.rate))}</Td>
                      {showProgress && (
                        <>
                          <Td align="right">{formatQty(p.delivered)}</Td>
                          <Td align="right" className={p.remaining === 0 ? 'font-medium text-emerald-700' : 'font-medium text-amber-700'}>
                            {formatQty(p.remaining)}
                          </Td>
                        </>
                      )}
                    </tr>
                  )
                })}
              </tbody>
              <tfoot>
                <tr className="border-t border-slate-200">
                  <Td className="font-medium text-slate-900">Items value (basic, before freight and GST)</Td>
                  <Td />
                  <Td />
                  <Td align="right" className="font-semibold text-slate-900">
                    {formatMoney(basicValue)}
                  </Td>
                  {showProgress && (
                    <>
                      <Td />
                      <Td />
                    </>
                  )}
                </tr>
              </tfoot>
            </Table>
            {sor.payload.notes && (
              <div className="border-t border-slate-100 px-5 py-3 text-sm text-slate-600">
                <p className="font-medium text-slate-700">Notes from Sales</p>
                <p className="mt-0.5 whitespace-pre-wrap">{sor.payload.notes}</p>
              </div>
            )}
          </Card>

          {store && deliverable && <RecordDeliveryCard key={sor.payload.deliveries.length} sor={sor} onSaved={(next) => updated(next, 'Delivery recorded.')} />}

          {(showProgress || sor.payload.deliveries.length > 0) && (
            <Card title="Deliveries" bodyClassName="p-0">
              {sor.payload.deliveries.length === 0 ? (
                <div className="p-4">
                  <EmptyState title="No deliveries recorded yet" />
                </div>
              ) : (
                <Table>
                  <thead>
                    <tr>
                      <Th>Date</Th>
                      <Th>Quantities</Th>
                      <Th>Remarks</Th>
                      <Th>Recorded</Th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {sor.payload.deliveries.map((d) => (
                      <tr key={d.delivery_id}>
                        <Td>{formatDate(d.delivered_at)}</Td>
                        <Td>
                          {Object.entries(d.quantities).map(([itemId, qty]) => (
                            <div key={itemId}>
                              {formatQty(qty)} × {sor.payload.items.find((i) => i.item_id === itemId)?.description ?? itemId}
                            </div>
                          ))}
                        </Td>
                        <Td className="whitespace-pre-wrap">{d.remarks ?? '—'}</Td>
                        <Td>
                          {formatDateTime(d.created_at)}
                          <div className="text-xs text-slate-500">{nameOf(d.actor_id, d.actor_name)}</div>
                        </Td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
              )}
            </Card>
          )}
        </div>

        <div className="space-y-6">
          <Card title="Store review">
            {sor.payload.review_history.length === 0 ? (
              <p className="text-sm text-slate-500">Waiting for Store review.</p>
            ) : (
              <Timeline
                entries={sor.payload.review_history.map((r, i) => ({
                  key: `${r.at}-${i}`,
                  title: r.decision === 'Rejected' ? `Rejected — ${r.rejection_category}` : 'Approved in full',
                  meta: `${formatDateTime(r.at)} · ${nameOf(r.actor_id, r.actor_name)}`,
                  body: (
                    <>
                      {r.remarks && <p>{r.remarks}</p>}
                      {r.affected_items.length > 0 && (
                        <p className="mt-1 text-xs">
                          Affected:{' '}
                          {r.affected_items
                            .map((itemId) => sor.payload.items.find((i) => i.item_id === itemId)?.description ?? itemId)
                            .join(', ')}
                        </p>
                      )}
                    </>
                  ),
                  tone: r.decision === 'Rejected' ? 'danger' : 'success',
                }))}
              />
            )}
          </Card>
          <Card title="Audit trail">
            <ErrorBanner error={audit.error} />
            {audit.data && (
              <Timeline
                entries={audit.data.map((h, i) => ({
                  key: `${h.occurred_at}-${i}`,
                  title: ACTION_LABELS[h.action] ?? h.action,
                  meta: `${formatDateTime(h.occurred_at)} · ${nameOf(h.actor_id, h.actor_name)}`,
                  body: h.reason,
                }))}
              />
            )}
          </Card>
        </div>
      </div>

      {dialog === 'approve' && <ApproveDialog sor={sor} onClose={() => setDialog(null)} onDone={(s) => updated(s, 'SOR approved. Deliveries can now be recorded.')} />}
      {dialog === 'reject' && <RejectDialog sor={sor} onClose={() => setDialog(null)} onDone={(s) => updated(s, 'SOR rejected and returned to Sales.')} />}
    </>
  )
}

function ApproveDialog({ sor, onClose, onDone }: { sor: Sor; onClose: () => void; onDone: (s: Sor) => void }) {
  const [remarks, setRemarks] = useState('')
  const { pending, error, run } = useAction()

  async function submit() {
    const res = await run(() => ordersApi.reviewSor(sor.record_id, { decision: 'Approved', remarks: remarks.trim() || undefined }))
    if (res) onDone(res)
  }

  return (
    <Modal
      open
      title={`Approve ${sor.payload.sor_number}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="success" onClick={submit} loading={pending}>
            Approve all items
          </Button>
        </>
      }
    >
      <Notice>Approval covers the whole SOR; partial approval is not supported. Partial deliveries can be recorded afterwards.</Notice>
      <ErrorBanner error={error} />
      <Field label="Remarks">
        <Textarea value={remarks} onChange={(e) => setRemarks(e.target.value)} placeholder="e.g. Stock available" />
      </Field>
    </Modal>
  )
}

function RejectDialog({ sor, onClose, onDone }: { sor: Sor; onClose: () => void; onDone: (s: Sor) => void }) {
  const [category, setCategory] = useState('')
  const [remarks, setRemarks] = useState('')
  const [affected, setAffected] = useState<string[]>([])
  const [errors, setErrors] = useState<Errors<'category' | 'remarks' | 'affected'>>({})
  const { pending, error, run } = useAction()

  const toggle = (itemId: string) =>
    setAffected((list) => (list.includes(itemId) ? list.filter((x) => x !== itemId) : [...list, itemId]))

  async function submit() {
    const found = {
      category: required(category, 'Enter a category'),
      remarks: required(remarks, 'Explain what Sales must correct'),
      affected: affected.length === 0 ? 'Tick at least one affected item' : undefined,
    }
    setErrors(found)
    if (hasErrors(found)) return
    const res = await run(() =>
      ordersApi.reviewSor(sor.record_id, {
        decision: 'Rejected',
        rejection_category: category.trim(),
        remarks: remarks.trim(),
        affected_items: affected,
      }),
    )
    if (res) onDone(res)
  }

  return (
    <Modal
      open
      title={`Reject ${sor.payload.sor_number}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="danger" onClick={submit} loading={pending}>
            Reject SOR
          </Button>
        </>
      }
    >
      <ErrorBanner error={error} />
      <Field label="Rejection category" required error={errors.category} hint="e.g. Pricing, Stock, Specification">
        <Input value={category} onChange={(e) => setCategory(e.target.value)} maxLength={120} autoFocus />
      </Field>
      <Field label="Remarks" required error={errors.remarks}>
        <Textarea value={remarks} onChange={(e) => setRemarks(e.target.value)} />
      </Field>
      <fieldset>
        <legend className="mb-1 text-sm font-medium text-slate-700">
          Affected items<span className="ml-0.5 text-rose-600">*</span>
        </legend>
        <div className="space-y-1.5 rounded-md border border-slate-200 p-3">
          {sor.payload.items.map((item) => (
            <label key={item.item_id} className="flex items-start gap-2 text-sm text-slate-700">
              <input
                type="checkbox"
                className="mt-0.5 rounded border-slate-300"
                checked={affected.includes(item.item_id)}
                onChange={() => toggle(item.item_id)}
              />
              <span>
                {item.description} · {formatQty(item.quantity)} {item.unit}
              </span>
            </label>
          ))}
        </div>
        {errors.affected && <p className="mt-1 text-xs font-medium text-rose-700">{errors.affected}</p>}
      </fieldset>
    </Modal>
  )
}

function RecordDeliveryCard({ sor, onSaved }: { sor: Sor; onSaved: (s: Sor) => void }) {
  const progress = sorProgress(sor).filter((p) => p.remaining > 0)
  const [date, setDate] = useState(todayIso)
  const [qty, setQty] = useState<Record<string, string>>({})
  const [remarks, setRemarks] = useState('')
  const { pending, error, run } = useAction()

  const quantities = Object.fromEntries(Object.entries(qty).filter(([, v]) => v !== '' && Number(v) > 0))
  const over = progress.filter((p) => Number(qty[p.item_id] || 0) > p.remaining)

  const dateProblem = dateNotAfter(date, todayIso(), 'A delivery cannot be recorded for a future date')

  async function submit() {
    const res = await run(() =>
      ordersApi.recordDelivery(sor.record_id, { delivered_at: date, quantities, remarks: remarks.trim() || undefined }),
    )
    if (res) {
      setQty({})
      setRemarks('')
      onSaved(res)
    }
  }

  return (
    <Card title="Record delivery">
      <div className="space-y-4">
        <ErrorBanner error={error} />
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Field label="Delivery date" required error={dateProblem} hint={describeLocalInput(date)}>
            <Input type="date" value={date} max={todayIso()} onChange={(e) => setDate(e.target.value)} />
          </Field>
          <Field label="Remarks" className="md:col-span-2">
            <Textarea value={remarks} onChange={(e) => setRemarks(e.target.value)} placeholder="e.g. First lot" rows={2} />
          </Field>
        </div>
        <Table>
          <thead>
            <tr>
              <Th>Item</Th>
              <Th align="right">Ordered</Th>
              <Th align="right">Delivered</Th>
              <Th align="right">Remaining</Th>
              <Th align="right">Delivering now</Th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {progress.map((p) => (
              <tr key={p.item_id}>
                <Td>{p.description}</Td>
                <Td align="right">{formatQty(p.ordered)}</Td>
                <Td align="right">{formatQty(p.delivered)}</Td>
                <Td align="right">{formatQty(p.remaining)}</Td>
                <Td align="right">
                  <div className="flex items-center justify-end gap-2">
                    <Input
                      type="number"
                      min="0"
                      max={p.remaining}
                      step="any"
                      value={qty[p.item_id] ?? ''}
                      onChange={(e) => setQty((q) => ({ ...q, [p.item_id]: e.target.value }))}
                      className="w-24 text-right"
                    />
                    <Button size="sm" variant="ghost" onClick={() => setQty((q) => ({ ...q, [p.item_id]: String(p.remaining) }))}>
                      All
                    </Button>
                  </div>
                </Td>
              </tr>
            ))}
          </tbody>
        </Table>
        {over.length > 0 && <p className="text-sm text-rose-600">A quantity is more than what remains for {over.map((p) => p.description).join(', ')}.</p>}
        <div className="flex justify-end">
          <Button
            onClick={submit}
            loading={pending}
            disabled={!date || !!dateProblem || Object.keys(quantities).length === 0 || over.length > 0}
          >
            Record delivery
          </Button>
        </div>
      </div>
    </Card>
  )
}
