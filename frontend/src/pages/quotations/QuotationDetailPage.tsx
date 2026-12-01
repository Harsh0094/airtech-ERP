import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { SENT_CHANNELS, type SentChannel } from '../../api/constants'
import { quotationsApi } from '../../api/quotations'
import type { Quotation } from '../../api/types'
import { useAuth } from '../../auth/AuthContext'
import { Timeline } from '../../components/Timeline'
import {
  Button,
  Card,
  DescriptionList,
  ErrorBanner,
  Field,
  Input,
  Loading,
  Modal,
  Notice,
  PageHeader,
  Select,
  StatusBadge,
  Table,
  Td,
  Textarea,
  Th,
} from '../../components/ui'
import { formatDate, formatDateTime, formatMoney, formatQty } from '../../lib/format'
import { canApproveQuotation, canWriteQuotation } from '../../lib/role'
import { useAction, useAsync } from '../../lib/useAsync'
import { useUserNames } from '../../lib/useUserNames'

type Dialog = 'submit' | 'approve' | 'reject' | 'sent' | 'won' | null

export function QuotationDetailPage() {
  const { id = '' } = useParams()
  const { user } = useAuth()
  const nameOf = useUserNames()
  const quote = useAsync(() => quotationsApi.get(id), [id])
  const history = useAsync(() => quotationsApi.history(id), [id])
  const [dialog, setDialog] = useState<Dialog>(null)
  const [flash, setFlash] = useState<string | null>(null)
  const pdf = useAction()

  if (quote.loading && !quote.data) return <Loading />
  if (!quote.data) return <ErrorBanner error={quote.error} />
  const q = quote.data

  const canWrite = canWriteQuotation(user?.role)
  const canApprove = canApproveQuotation(user?.role)
  const approvedForSending = q.approval_status === 'Approved' || q.approval_status === 'Not Required'

  const onSaved = (updated: Quotation, message: string) => {
    quote.setData({ ...q, ...updated })
    void quote.reload()
    void history.reload()
    setDialog(null)
    setFlash(message)
  }

  async function openPdf() {
    const res = await pdf.run(() => quotationsApi.pdf(q.quotation_id))
    if (!res) return
    const url = URL.createObjectURL(await res.blob())
    window.open(url, '_blank', 'noopener')
    setTimeout(() => URL.revokeObjectURL(url), 60_000)
  }

  return (
    <>
      <PageHeader
        title={
          <span className="flex items-center gap-3">
            {q.quotation_number} <StatusBadge status={q.status} />
          </span>
        }
        subtitle={
          <>
            <Link to={`/enquiries/${q.enquiry_id}`} className="text-indigo-600 hover:underline">
              Back to enquiry
            </Link>{' '}
            · {q.customer_name}
          </>
        }
        actions={
          <>
            <Button variant="secondary" onClick={openPdf} loading={pdf.pending}>
              PDF
            </Button>
            {canWrite && q.status === 'Draft' && <Button onClick={() => setDialog('submit')}>Submit for approval</Button>}
            {canApprove && q.status === 'Pending Approval' && q.approval_status === 'Pending' && (
              <>
                <Button variant="danger" onClick={() => setDialog('reject')}>
                  Reject
                </Button>
                <Button variant="success" onClick={() => setDialog('approve')}>
                  Approve
                </Button>
              </>
            )}
            {canWrite && (q.status === 'Pending Approval' || q.status === 'Under Negotiation') && (
              <Button onClick={() => setDialog('sent')} disabled={q.status === 'Pending Approval' && !approvedForSending}>
                Mark sent
              </Button>
            )}
            {canWrite && (q.status === 'Sent' || q.status === 'Under Negotiation') && (
              <Button variant="success" onClick={() => setDialog('won')}>
                Customer won
              </Button>
            )}
          </>
        }
      />

      <div className="space-y-4">
        {flash && <Notice tone="success">{flash}</Notice>}
        <ErrorBanner error={pdf.error} />
        {q.status === 'Pending Approval' && q.approval_status === 'Pending' && (
          <Notice tone="warning">Waiting for a Sales Manager to approve. The quotation cannot be sent until it is approved.</Notice>
        )}
      </div>

      <div className="mt-4 grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          <Card title="Summary">
            <DescriptionList
              items={[
                { label: 'Subject', value: q.subject },
                { label: 'Category', value: q.category },
                { label: 'Approval', value: <StatusBadge status={q.approval_status} /> },
                { label: 'Date', value: formatDate(q.quotation_date) },
                { label: 'Valid until', value: formatDate(q.valid_until) },
                { label: 'Created by', value: q.created_by_name },
                ...(q.sent_at
                  ? [
                      { label: 'Sent', value: `${formatDateTime(q.sent_at)} via ${q.channel ?? '—'}` },
                      { label: 'Recipient', value: q.recipient },
                    ]
                  : []),
              ]}
            />
          </Card>

          <Card title="Items" bodyClassName="p-0">
            <Table>
              <thead>
                <tr>
                  <Th>#</Th>
                  <Th>Description</Th>
                  <Th align="right">Qty</Th>
                  <Th align="right">Rate</Th>
                  <Th align="right">Duration</Th>
                  <Th align="right">Line total</Th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {q.items.map((i) => (
                  <tr key={i.item_id}>
                    <Td>{i.position}</Td>
                    <Td>
                      {i.description}
                      {i.product_code && <div className="text-xs text-slate-500">{i.product_code}</div>}
                    </Td>
                    <Td align="right">
                      {formatQty(i.quantity)} {i.unit}
                    </Td>
                    <Td align="right">{formatMoney(i.rate)}</Td>
                    <Td align="right">{formatQty(i.duration)}</Td>
                    <Td align="right">{formatMoney(i.line_total)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <dl className="ml-auto w-72 space-y-1 px-5 py-4 text-sm">
              <TotalRow label="Subtotal" value={q.subtotal} />
              <TotalRow label="Freight" value={q.freight} />
              <TotalRow label="Taxable amount" value={q.taxable_amount} />
              <TotalRow label={`${q.tax_type} @ ${q.tax_percent}%`} value={q.tax_amount} />
              <TotalRow label="Security deposit" value={q.security_deposit} />
              <div className="flex justify-between border-t border-slate-200 pt-2 text-base font-semibold text-slate-900">
                <dt>Total</dt>
                <dd className="tabular-nums">{formatMoney(q.total_amount)}</dd>
              </div>
            </dl>
          </Card>

          {(q.terms.length > 0 || q.scope_clauses.length > 0) && (
            <Card title="Terms & scope">
              <div className="grid grid-cols-1 gap-4 text-sm md:grid-cols-2">
                <ul className="list-disc space-y-1 pl-5">
                  {q.terms.map((t) => (
                    <li key={t}>{t}</li>
                  ))}
                </ul>
                <ul className="list-disc space-y-1 pl-5">
                  {q.scope_clauses.map((t) => (
                    <li key={t}>{t}</li>
                  ))}
                </ul>
              </div>
            </Card>
          )}
        </div>

        <div className="space-y-6">
          <Card title="History">
            <ErrorBanner error={history.error} />
            {history.data && (
              <Timeline
                entries={history.data.map((h) => ({
                  key: h.history_id,
                  title: (
                    <span className="flex flex-wrap items-center gap-1.5">
                      {h.previous_status && (
                        <>
                          <StatusBadge status={h.previous_status} /> <span className="text-slate-400">→</span>
                        </>
                      )}
                      <StatusBadge status={h.new_status} />
                    </span>
                  ),
                  meta: `${formatDateTime(h.changed_at)} · ${h.changed_by_name ?? nameOf(h.changed_by_user_id)}`,
                  body: h.note,
                  tone: h.new_status === 'Won' ? 'success' : h.new_status === 'Lost' ? 'danger' : 'default',
                }))}
              />
            )}
          </Card>
          {!!q.approval_history?.length && (
            <Card title="Approval trail">
              <Timeline
                entries={q.approval_history.map((a, i) => ({
                  key: `${String(a.at)}-${i}`,
                  title: String(a.decision ?? ''),
                  meta: `${formatDateTime(a.at as string | undefined)} · ${
                    (a.actor_name as string | undefined) ?? nameOf(a.actor_id as string | undefined)
                  }`,
                  body: a.comments ? String(a.comments) : undefined,
                  tone: a.decision === 'Approved' ? 'success' : a.decision === 'Rejected' ? 'danger' : 'default',
                }))}
              />
            </Card>
          )}
        </div>
      </div>

      {dialog === 'submit' && (
        <NotesDialog
          title="Submit for approval"
          label="Note for the approver"
          confirm="Submit"
          onClose={() => setDialog(null)}
          action={(notes) => quotationsApi.setStatus(q.quotation_id, 'Pending Approval', notes)}
          onDone={(u) =>
            onSaved(u, u.approval_status === 'Not Required' ? 'No approval is required; you can send it now.' : 'Submitted for approval.')
          }
        />
      )}
      {dialog === 'approve' && (
        <NotesDialog
          title="Approve quotation"
          label="Comments"
          confirm="Approve"
          variant="success"
          onClose={() => setDialog(null)}
          action={(comments) => quotationsApi.decide(q.quotation_id, 'Approved', comments)}
          onDone={(u) => onSaved(u, 'Quotation approved. Sales can now send it.')}
        />
      )}
      {dialog === 'reject' && (
        <NotesDialog
          title="Reject quotation"
          label="Reason"
          required
          confirm="Reject"
          variant="danger"
          onClose={() => setDialog(null)}
          action={(comments) => quotationsApi.decide(q.quotation_id, 'Rejected', comments)}
          onDone={(u) => onSaved(u, 'Quotation rejected and returned to Draft.')}
        />
      )}
      {dialog === 'won' && (
        <NotesDialog
          title="Customer accepted — mark Won"
          label="Notes"
          confirm="Mark won"
          variant="success"
          onClose={() => setDialog(null)}
          action={(notes) => quotationsApi.setStatus(q.quotation_id, 'Won', notes)}
          onDone={(u) => onSaved(u, 'Marked Won. Register the PO/WO from the enquiry page.')}
        />
      )}
      {dialog === 'sent' && (
        <SentDialog
          quotation={q}
          onClose={() => setDialog(null)}
          onDone={(u) => onSaved(u, 'Recorded as sent to the customer.')}
        />
      )}
    </>
  )
}

function TotalRow({ label, value }: { label: string; value: number | string }) {
  return (
    <div className="flex justify-between text-slate-600">
      <dt>{label}</dt>
      <dd className="tabular-nums text-slate-900">{formatMoney(value)}</dd>
    </div>
  )
}

function NotesDialog({
  title,
  label,
  confirm,
  required,
  variant = 'primary',
  action,
  onDone,
  onClose,
}: {
  title: string
  label: string
  confirm: string
  required?: boolean
  variant?: 'primary' | 'success' | 'danger'
  action: (text?: string) => Promise<Quotation>
  onDone: (q: Quotation) => void
  onClose: () => void
}) {
  const [text, setText] = useState('')
  const { pending, error, run } = useAction()

  async function submit() {
    const result = await run(() => action(text.trim() || undefined))
    if (result) onDone(result)
  }

  return (
    <Modal
      open
      title={title}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant={variant} onClick={submit} loading={pending} disabled={required && !text.trim()}>
            {confirm}
          </Button>
        </>
      }
    >
      <ErrorBanner error={error} />
      <Field label={label} required={required}>
        <Textarea value={text} onChange={(e) => setText(e.target.value)} autoFocus />
      </Field>
    </Modal>
  )
}

function SentDialog({ quotation, onDone, onClose }: { quotation: Quotation; onDone: (q: Quotation) => void; onClose: () => void }) {
  const [recipient, setRecipient] = useState('')
  const [channel, setChannel] = useState<SentChannel>('Email')
  const [notes, setNotes] = useState('')
  const { pending, error, run } = useAction()

  async function submit() {
    const result = await run(() =>
      quotationsApi.markSent(quotation.quotation_id, {
        recipient: recipient.trim(),
        channel,
        notes: notes.trim() || undefined,
      }),
    )
    if (result) onDone(result)
  }

  return (
    <Modal
      open
      title="Record quotation as sent"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} loading={pending} disabled={!recipient.trim()}>
            Mark sent
          </Button>
        </>
      }
    >
      <p className="text-sm text-slate-600">
        The ERP does not send email; this records how and to whom you sent {quotation.quotation_number}.
      </p>
      <ErrorBanner error={error} />
      <div className="grid grid-cols-2 gap-4">
        <Field label="Recipient" required className="col-span-2">
          <Input value={recipient} onChange={(e) => setRecipient(e.target.value)} placeholder="Email, phone or name" autoFocus />
        </Field>
        <Field label="Channel">
          <Select value={channel} onChange={(e) => setChannel(e.target.value as SentChannel)} options={SENT_CHANNELS} />
        </Field>
        <Field label="Notes" className="col-span-2">
          <Textarea value={notes} onChange={(e) => setNotes(e.target.value)} rows={2} />
        </Field>
      </div>
    </Modal>
  )
}
