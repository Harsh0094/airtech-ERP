import { useState, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { LOST_REASONS, SENT_CHANNELS, type CustomerOutcome, type LostReason, type SentChannel } from '../../api/constants'
import { quotationsApi } from '../../api/quotations'
import type {
  CustomerResponseResult,
  EmailDraftDefaults,
  PdfMode,
  Quotation,
  QuotationFieldChange,
  QuotationPart,
  QuotationHistoryRow,
  QuotationSentAs,
} from '../../api/types'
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
import {
  describeLocalInput,
  formatDate,
  formatDateTime,
  formatMoney,
  formatQty,
  localInputToIso,
  nextWorkingDayAt,
  toLocalInput,
} from '../../lib/format'
import { isEditable, isOwnSubmission, quotationStatusLabel } from '../../lib/quotation'
import { totalsRows } from '../../lib/totals'
import { inclusionLabel, savedBlankRateLines } from '../../lib/accessoryForm'
import { DamageTable } from './QuotationForm'
import { canApproveQuotation, canWriteQuotation } from '../../lib/role'
import { useAction, useAsync } from '../../lib/useAsync'
import { useUserNames } from '../../lib/useUserNames'
import { hasErrors, notInPast, required as requiredText, type Errors } from '../../lib/validate'

type Dialog = 'submit' | 'approve' | 'reject' | 'send' | 'sent' | 'emailSent' | 'response' | null

export function QuotationDetailPage() {
  const { id = '' } = useParams()
  const { user } = useAuth()
  const navigate = useNavigate()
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
  const awaitingDecision = q.status === 'Pending Approval' && q.approval_status === 'Pending'
  // DD-008: the submitter cannot approve or reject their own quotation.
  const ownSubmission = isOwnSubmission(q, user?.user_id)
  // DD-015 (6c): a blank rate blocks Submit for approval (the backend refuses it too).
  const blankRates = savedBlankRateLines(q.parts?.length ? q.parts : [{ letter: 'A', items: q.items }])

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
            {q.quotation_number} <StatusBadge status={quotationStatusLabel(q)} />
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
            {canWrite && isEditable(q) && (
              <Button variant="secondary" onClick={() => navigate(`/quotations/${q.quotation_id}/edit`)}>
                Edit
              </Button>
            )}
            {canWrite && q.status === 'Draft' && (
              <Button
                onClick={() => setDialog('submit')}
                disabled={blankRates.length > 0}
                title={blankRates.length ? `Rate is blank on ${blankRates.join(', ')}` : undefined}
              >
                Submit for approval
              </Button>
            )}
            {canApprove && awaitingDecision && !ownSubmission && (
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
              <>
                <Button
                  variant="secondary"
                  onClick={() => setDialog('sent')}
                  disabled={q.status === 'Pending Approval' && !approvedForSending}
                  title="Record a quotation sent by WhatsApp, hand delivery or another channel"
                >
                  Mark sent (other channel)
                </Button>
                <Button onClick={() => setDialog('send')} disabled={q.status === 'Pending Approval' && !approvedForSending}>
                  Send quotation
                </Button>
              </>
            )}
            {canWrite && (q.status === 'Sent' || q.status === 'Under Negotiation') && (
              <Button variant="success" onClick={() => setDialog('response')}>
                Customer response
              </Button>
            )}
          </>
        }
      />

      <div className="space-y-4">
        {flash && <Notice tone="success">{flash}</Notice>}
        <ErrorBanner error={pdf.error} />
        {q.status === 'Draft' && blankRates.length > 0 && (
          <Notice tone="warning">
            Rate is blank on {blankRates.join(', ')}. Edit the draft and enter every rate before submitting for approval.
          </Notice>
        )}
        {awaitingDecision && (
          <Notice tone="warning">
            {ownSubmission && canApprove
              ? 'You submitted this quotation, so another Sales Manager or Admin must approve it.'
              : 'Waiting for a Sales Manager or Admin to approve. The quotation cannot be sent until it is approved.'}
          </Notice>
        )}
        {q.status === 'Pending Approval' && approvedForSending && !q.outlook_draft && (
          <Notice tone="success">
            Ready to send. Use “Send quotation” to create the Outlook draft, or “Mark sent (other channel)” for WhatsApp, hand
            delivery or another channel.
          </Notice>
        )}
        {q.outlook_draft && (
          <Notice tone="warning">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span>
                Outlook draft created {formatDateTime(q.outlook_draft.at)} for {q.outlook_draft.to.join(', ')}. It is not
                recorded as sent yet: after you send the email from Outlook, click “Mark as sent”.
              </span>
              {canWrite && <Button onClick={() => setDialog('emailSent')}>Mark as sent</Button>}
            </div>
          </Notice>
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
                ...(q.submitted_by_name ? [{ label: 'Submitted by', value: q.submitted_by_name }] : []),
                ...(q.next_follow_up_at ? [{ label: 'Next follow-up', value: formatDateTime(q.next_follow_up_at) }] : []),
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
            {q.send_notes && (
              <div className="mt-4 border-t border-slate-100 pt-3">
                <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Send notes</p>
                <p className="mt-1 whitespace-pre-wrap text-sm text-slate-900">{q.send_notes}</p>
              </div>
            )}
            {q.revision_reason && (
              <div className="mt-4 border-t border-slate-100 pt-3">
                <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Revision reason</p>
                <p className="mt-1 whitespace-pre-wrap text-sm text-slate-900">{q.revision_reason}</p>
              </div>
            )}
          </Card>

          {(q.body_text || (q.attendee_names?.length ?? 0) > 0) && (
            <Card title="Letter">
              {(q.attendee_names?.length ?? 0) > 0 && (
                <p className="mb-3 text-sm text-slate-600">
                  <span className="font-medium text-slate-700">Our attendee(s):</span> {q.attendee_names.join(', ')}
                </p>
              )}
              {q.body_text && <p className="whitespace-pre-wrap text-sm text-slate-900">{q.body_text}</p>}
            </Card>
          )}

          <QuotationParts q={q} />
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
                  meta: `${formatDateTime(h.changed_at)} · ${nameOf(h.changed_by_user_id, h.changed_by_name)}`,
                  body: Array.isArray(h.changes) && h.changes.length ? (
                    <>
                      {h.note}
                      <DraftChanges changes={h.changes} />
                    </>
                  ) : h.changes && !Array.isArray(h.changes) && h.changes.pdf_mode ? (
                    <>
                      {h.note}
                      <p className="mt-1 text-xs text-slate-600">{sentAsText(h.changes, isDraftRow(h))}</p>
                    </>
                  ) : (
                    h.note
                  ),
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
                    nameOf(a.actor_id, a.actor_name)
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
      {dialog === 'response' && (
        <CustomerResponseDialog
          quotation={q}
          onClose={() => setDialog(null)}
          onDone={(result) => {
            if (result.revision) {
              setDialog(null)
              navigate(`/quotations/${result.revision.quotation_id}`)
              return
            }
            onSaved(result.quotation, RESPONSE_MESSAGES[result.outcome](result))
          }}
        />
      )}
      {dialog === 'send' && (
        <SendQuotationDialog
          quotation={q}
          onClose={() => setDialog(null)}
          onDone={(u) =>
            onSaved(
              u,
              'Outlook draft downloaded. Open it, check it and click Send in Outlook, then click “Mark as sent” here.',
            )
          }
        />
      )}
      {dialog === 'emailSent' && q.outlook_draft && (
        <EmailSentDialog
          quotation={q}
          onClose={() => setDialog(null)}
          onDone={(u) => onSaved(u, 'Recorded as sent to the customer. A follow-up has been scheduled.')}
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

function TotalRow({ label, value }: { label: ReactNode; value: number | string }) {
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

// Email goes through "Send quotation" (Outlook draft, DD-012). "Mark sent" records the other channels.
const MANUAL_CHANNELS = SENT_CHANNELS.filter((c) => c !== 'Email')

/** Comma, semicolon or space separated addresses. */
const addressList = (text: string) =>
  text
    .split(/[,;\s]+/)
    .map((a) => a.trim())
    .filter(Boolean)

/** DD-012: the email form. Submitting downloads an .eml draft for Outlook and records the quotation as Sent. */
function SendQuotationDialog({
  quotation,
  onDone,
  onClose,
}: {
  quotation: Quotation
  onDone: (q: Quotation) => void
  onClose: () => void
}) {
  const defaults = useAsync(() => quotationsApi.emailDraft(quotation.quotation_id), [quotation.quotation_id])
  if (!defaults.data) {
    return (
      <Modal open title="Send quotation" onClose={onClose}>
        {defaults.error ? <ErrorBanner error={defaults.error} /> : <Loading />}
      </Modal>
    )
  }
  return <SendQuotationForm quotation={quotation} defaults={defaults.data} onDone={onDone} onClose={onClose} />
}

function SendQuotationForm({
  quotation,
  defaults,
  onDone,
  onClose,
}: {
  quotation: Quotation
  defaults: EmailDraftDefaults
  onDone: (q: Quotation) => void
  onClose: () => void
}) {
  const [to, setTo] = useState(defaults.to.join(', '))
  const [cc, setCc] = useState(defaults.cc.join(', '))
  const [subject, setSubject] = useState(defaults.subject)
  const [body, setBody] = useState(defaults.body)
  // DD-007: a follow-up is scheduled for this time. Default 3 working days later at 11:00.
  const [followUp, setFollowUp] = useState(() => toLocalInput(nextWorkingDayAt(3, 11)))
  const [errors, setErrors] = useState<Errors<'to' | 'subject' | 'body' | 'followUp'>>({})
  // DD-016 rule 8: offered only when the quotation has several parts.
  const [pdfMode, setPdfMode] = useState<PdfMode>('combined')
  const multiPart = defaults.part_count > 1
  const attachments = defaults.attachment_names?.[multiPart ? pdfMode : 'combined'] ?? [defaults.attachment_name]
  const [minNow] = useState(() => toLocalInput(new Date()))
  const { pending, error, run } = useAction()

  async function submit() {
    const found = {
      to: addressList(to).length ? undefined : 'Enter at least one email address',
      subject: requiredText(subject, 'Enter a subject'),
      body: requiredText(body, 'Enter the email text'),
      followUp: requiredText(followUp, 'Choose when to follow up') ?? notInPast(followUp, 'The follow-up must be in the future'),
    }
    setErrors(found)
    if (hasErrors(found)) return
    const result = await run(async () => {
      const res = await quotationsApi.outlookDraft(quotation.quotation_id, {
        to: addressList(to),
        cc: addressList(cc),
        subject: subject.trim(),
        body,
        follow_up_at: localInputToIso(followUp),
        pdf_mode: multiPart ? pdfMode : 'combined',
      })
      downloadBlob(await res.blob(), defaults.attachment_name.replace(/\.pdf$/, '.eml'))
      return quotationsApi.get(quotation.quotation_id)
    })
    if (result) onDone(result)
  }

  return (
    <Modal
      open
      title={`Send ${quotation.quotation_number}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} loading={pending}>
            Create Outlook draft
          </Button>
        </>
      }
    >
      <p className="text-sm text-slate-600">
        The ERP does not send the email. It downloads a draft with the PDF attached: open it, check it and click Send in
        Outlook. The quotation stays “Ready to send” until you click “Mark as sent”.
      </p>
      <ErrorBanner error={error} />
      <div className="grid grid-cols-2 gap-4">
        <Field label="To" required className="col-span-2" error={errors.to} hint="Separate several addresses with commas.">
          <Input value={to} onChange={(e) => setTo(e.target.value)} autoFocus />
        </Field>
        <Field label="CC" className="col-span-2">
          <Input value={cc} onChange={(e) => setCc(e.target.value)} />
        </Field>
        <Field label="Subject" required className="col-span-2" error={errors.subject}>
          <Input value={subject} onChange={(e) => setSubject(e.target.value)} maxLength={1000} />
        </Field>
        <Field label="Message" required className="col-span-2" error={errors.body}>
          <Textarea value={body} onChange={(e) => setBody(e.target.value)} rows={12} />
        </Field>
        {multiPart && (
          <fieldset className="col-span-2 space-y-1 text-sm text-slate-700">
            <legend className="mb-1 text-sm font-medium text-slate-700">PDF attachments</legend>
            <label className="flex items-center gap-2">
              <input type="radio" name="pdf-mode" checked={pdfMode === 'combined'} onChange={() => setPdfMode('combined')} />
              Combine all parts in one PDF
            </label>
            <label className="flex items-center gap-2">
              <input type="radio" name="pdf-mode" checked={pdfMode === 'per_part'} onChange={() => setPdfMode('per_part')} />
              Separate PDF per part, same email
              <span className="text-xs text-slate-500">(each with its own letter, terms and scope)</span>
            </label>
          </fieldset>
        )}
        <Field label={attachments.length > 1 ? `Attachments (${attachments.length})` : 'Attachment'}>
          <ul className="pt-2 text-sm text-slate-700">
            {attachments.map((name) => (
              <li key={name} className="break-all">
                {name}
              </li>
            ))}
          </ul>
        </Field>
        <Field label="Follow up on" required error={errors.followUp} hint={describeLocalInput(followUp)}>
          <Input type="datetime-local" value={followUp} min={minNow} onChange={(e) => setFollowUp(e.target.value)} />
        </Field>
      </div>
    </Modal>
  )
}

/** DD-017: the history row of a generated Outlook draft (status unchanged, not a send). */
const isDraftRow = (h: QuotationHistoryRow) =>
  !!h.changes && !Array.isArray(h.changes) && 'kind' in h.changes && h.changes.kind === 'outlook_draft'

/** DD-016 rule 8: "Sent as separate PDFs (one per part): A.pdf, B.pdf" on the history row. */
function sentAsText(sentAs: QuotationSentAs, draft = false) {
  const separate = sentAs.pdf_mode === 'per_part' && sentAs.attachments.length > 1
  const how = draft
    ? separate
      ? 'Draft with separate PDFs (one per part)'
      : 'Draft with one PDF'
    : separate
      ? 'Sent as separate PDFs (one per part)'
      : 'Sent as one PDF'
  return sentAs.attachments.length ? `${how}: ${sentAs.attachments.join(', ')}` : how
}

/** DD-017: "Did you send the email to the customer?" Yes records the real send. */
function EmailSentDialog({ quotation, onDone, onClose }: { quotation: Quotation; onDone: (q: Quotation) => void; onClose: () => void }) {
  const draft = quotation.outlook_draft!
  const [followUp, setFollowUp] = useState(() =>
    toLocalInput(draft.follow_up_at && new Date(draft.follow_up_at) > new Date() ? new Date(draft.follow_up_at) : nextWorkingDayAt(3, 11)),
  )
  const [errors, setErrors] = useState<Errors<'followUp'>>({})
  const [minNow] = useState(() => toLocalInput(new Date()))
  const { pending, error, run } = useAction()

  async function submit() {
    const found = {
      followUp: requiredText(followUp, 'Choose when to follow up') ?? notInPast(followUp, 'The follow-up must be in the future'),
    }
    setErrors(found)
    if (hasErrors(found)) return
    const result = await run(() => quotationsApi.markEmailSent(quotation.quotation_id, { follow_up_at: localInputToIso(followUp) }))
    if (result) onDone(result)
  }

  return (
    <Modal
      open
      title="Mark as sent"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            No, not yet
          </Button>
          <Button onClick={submit} loading={pending}>
            Yes, mark as sent
          </Button>
        </>
      }
    >
      <p className="text-sm font-medium text-slate-900">Did you send the email to the customer?</p>
      <p className="mt-1 text-sm text-slate-600">
        {quotation.quotation_number} will be recorded as sent by email to {draft.to.join(', ')} now
        {draft.attachments.length ? `, with ${draft.attachments.join(', ')}` : ''}.
      </p>
      <ErrorBanner error={error} />
      <div className="mt-4">
        <Field label="Follow up on" required error={errors.followUp} hint={describeLocalInput(followUp)}>
          <Input type="datetime-local" value={followUp} min={minNow} onChange={(e) => setFollowUp(e.target.value)} />
        </Field>
      </div>
    </Modal>
  )
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
}

function SentDialog({ quotation, onDone, onClose }: { quotation: Quotation; onDone: (q: Quotation) => void; onClose: () => void }) {
  // A re-send (from Under Negotiation) starts from the previous recipient and channel.
  const [recipient, setRecipient] = useState(quotation.recipient ?? '')
  const [channel, setChannel] = useState<SentChannel>(
    quotation.channel && quotation.channel !== 'Email' ? quotation.channel : 'WhatsApp',
  )
  // DD-007: a follow-up is scheduled for this time. Default 3 working days later at 11:00.
  const [followUp, setFollowUp] = useState(() => toLocalInput(nextWorkingDayAt(3, 11)))
  const [notes, setNotes] = useState('')
  const [errors, setErrors] = useState<Errors<'recipient' | 'followUp'>>({})
  const [minNow] = useState(() => toLocalInput(new Date()))
  const { pending, error, run } = useAction()

  async function submit() {
    const found = {
      recipient: requiredText(recipient, 'Enter who it was sent to'),
      followUp: requiredText(followUp, 'Choose when to follow up') ?? notInPast(followUp, 'The follow-up must be in the future'),
    }
    setErrors(found)
    if (hasErrors(found)) return
    const result = await run(() =>
      quotationsApi.markSent(quotation.quotation_id, {
        recipient: recipient.trim(),
        channel,
        follow_up_at: localInputToIso(followUp),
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
          <Button onClick={submit} loading={pending}>
            Mark sent
          </Button>
        </>
      }
    >
      <p className="text-sm text-slate-600">
        Records how and to whom you sent {quotation.quotation_number} by WhatsApp, hand delivery or another channel
        (phone: Other). To email it, use “Send quotation”.
      </p>
      <ErrorBanner error={error} />
      <div className="grid grid-cols-2 gap-4">
        <Field label="Recipient" required className="col-span-2" error={errors.recipient}>
          <Input value={recipient} onChange={(e) => setRecipient(e.target.value)} placeholder="Email, phone or name" autoFocus />
        </Field>
        <Field label="Channel">
          <Select value={channel} onChange={(e) => setChannel(e.target.value as SentChannel)} options={MANUAL_CHANNELS} />
        </Field>
        <Field label="Follow up on" required error={errors.followUp} hint={describeLocalInput(followUp)}>
          <Input type="datetime-local" value={followUp} min={minNow} onChange={(e) => setFollowUp(e.target.value)} />
        </Field>
        <Field label="Notes" className="col-span-2" hint="Shown in the quotation history.">
          <Textarea value={notes} onChange={(e) => setNotes(e.target.value)} rows={3} />
        </Field>
      </div>
    </Modal>
  )
}

const RESPONSE_MESSAGES: Record<CustomerOutcome, (r: CustomerResponseResult) => string> = {
  Won: () => 'Marked Won. Register the PO/WO from the enquiry page.',
  Negotiation: () => 'Marked Under Negotiation. A follow-up has been scheduled.',
  'Revision Requested': () => 'Revision created.',
  Lost: (r) =>
    r.enquiry_marked_lost
      ? 'Marked Lost. The enquiry is now Lost too; a manager can reopen it.'
      : 'Marked Lost. The enquiry stays open because another quotation on it is still open.',
}

const OUTCOME_CHOICES: { value: CustomerOutcome; label: string; help: string }[] = [
  { value: 'Won', label: 'Accepted (Won)', help: 'The customer accepted. Next, register the PO/WO.' },
  { value: 'Negotiation', label: 'Negotiating', help: 'The customer is discussing price or terms. A follow-up is scheduled.' },
  {
    value: 'Revision Requested',
    label: 'Revision requested',
    help: 'Creates a new Draft revision (it needs approval again) and a task to prepare it.',
  },
  { value: 'Lost', label: 'Rejected (Lost)', help: 'Also closes the enquiry as Lost if no other quotation on it is open.' },
]

/** Record the customer's response to a sent quotation (PRD §10.5, DD-009). */
function CustomerResponseDialog({
  quotation,
  onDone,
  onClose,
}: {
  quotation: Quotation
  onDone: (result: CustomerResponseResult) => void
  onClose: () => void
}) {
  // Negotiation is offered only from Sent; while negotiating, re-send with "Mark sent" instead.
  const choices = OUTCOME_CHOICES.filter((c) => c.value !== 'Negotiation' || quotation.status === 'Sent')
  // F17: nothing is pre-selected, so the response is always a deliberate choice.
  const [outcome, setOutcome] = useState<CustomerOutcome | ''>('')
  const [notes, setNotes] = useState('')
  const [lostReason, setLostReason] = useState<LostReason | ''>('')
  const [lostDetails, setLostDetails] = useState('')
  const [revisionDetails, setRevisionDetails] = useState('')
  const [followUp, setFollowUp] = useState('')
  const [errors, setErrors] = useState<Errors<'outcome' | 'lostReason' | 'lostDetails' | 'revisionDetails' | 'followUp'>>({})
  const [minNow] = useState(() => toLocalInput(new Date()))
  const { pending, error, run } = useAction()
  const needsFollowUp = outcome === 'Negotiation' || outcome === 'Revision Requested'

  function choose(value: CustomerOutcome) {
    setOutcome(value)
    setErrors({})
    // Suggested follow-up: 2 working days for negotiation, the next working day to prepare a revision.
    if (value === 'Negotiation') setFollowUp(toLocalInput(nextWorkingDayAt(2, 11)))
    if (value === 'Revision Requested') setFollowUp(toLocalInput(nextWorkingDayAt(1, 11)))
  }

  async function submit() {
    const found = {
      outcome: outcome ? undefined : 'Choose what the customer said',
      lostReason: outcome === 'Lost' ? requiredText(lostReason, 'Choose why the customer rejected it') : undefined,
      lostDetails: outcome === 'Lost' ? requiredText(lostDetails, 'Describe why') : undefined,
      revisionDetails:
        outcome === 'Revision Requested' ? requiredText(revisionDetails, 'Describe what the customer wants changed') : undefined,
      followUp: needsFollowUp
        ? (requiredText(followUp, 'Choose when to follow up') ?? notInPast(followUp, 'The follow-up must be in the future'))
        : undefined,
    }
    setErrors(found)
    if (hasErrors(found) || !outcome) return
    const chosenOutcome = outcome
    const result = await run(() =>
      quotationsApi.customerResponse(quotation.quotation_id, {
        outcome: chosenOutcome,
        notes: notes.trim() || undefined,
        lost_reason: outcome === 'Lost' && lostReason ? lostReason : undefined,
        lost_reason_details: outcome === 'Lost' ? lostDetails.trim() : undefined,
        revision_details: outcome === 'Revision Requested' ? revisionDetails.trim() : undefined,
        follow_up_at: needsFollowUp && followUp ? localInputToIso(followUp) : undefined,
      }),
    )
    if (result) onDone(result)
  }

  const chosen = choices.find((c) => c.value === outcome)
  return (
    <Modal
      open
      title={`Customer response to ${quotation.quotation_number}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant={outcome === 'Lost' ? 'danger' : outcome === 'Won' ? 'success' : 'primary'} onClick={submit} loading={pending}>
            Record response
          </Button>
        </>
      }
    >
      <ErrorBanner error={error} />
      <fieldset className="grid grid-cols-2 gap-2">
        <legend className="mb-1 text-sm font-medium text-slate-700">What did the customer say?</legend>
        {choices.map((c) => (
          <label
            key={c.value}
            className={`flex cursor-pointer items-center gap-2 rounded-md border px-3 py-2 text-sm ${
              outcome === c.value ? 'border-indigo-500 bg-indigo-50 text-indigo-900' : 'border-slate-200 text-slate-700'
            }`}
          >
            <input type="radio" name="outcome" checked={outcome === c.value} onChange={() => choose(c.value)} />
            {c.label}
          </label>
        ))}
      {errors.outcome && <p className="col-span-2 text-xs font-medium text-rose-700">{errors.outcome}</p>}
      </fieldset>
      {chosen && <p className="text-sm text-slate-600">{chosen.help}</p>}
      {outcome === 'Lost' && (
        <>
          <Field label="Reason" required error={errors.lostReason}>
            <Select
              value={lostReason}
              onChange={(e) => setLostReason(e.target.value as LostReason)}
              options={LOST_REASONS}
              placeholder="Select…"
            />
          </Field>
          <Field label="Details" required error={errors.lostDetails}>
            <Textarea value={lostDetails} onChange={(e) => setLostDetails(e.target.value)} rows={2} maxLength={2000} />
          </Field>
        </>
      )}
      {outcome === 'Revision Requested' && (
        <Field label="What should change?" required error={errors.revisionDetails}>
          <Textarea value={revisionDetails} onChange={(e) => setRevisionDetails(e.target.value)} rows={3} maxLength={3000} />
        </Field>
      )}
      {needsFollowUp && (
        <Field label="Follow up on" required error={errors.followUp} hint={describeLocalInput(followUp)}>
          <Input type="datetime-local" value={followUp} min={minNow} onChange={(e) => setFollowUp(e.target.value)} />
        </Field>
      )}
      <Field label="Notes">
        <Textarea value={notes} onChange={(e) => setNotes(e.target.value)} rows={2} maxLength={3000} />
      </Field>
    </Modal>
  )
}

// ---- DD-014: parts -----------------------------------------------------------------------

/** The saved parts, or the header as one part for a quotation read before Phase 5. */
function partsOf(q: Quotation): QuotationPart[] {
  if (q.parts?.length) return q.parts
  return [
    {
      part_id: q.quotation_id,
      position: 1,
      letter: 'A',
      category: q.category,
      title: null,
      show_tax: true,
      note: null,
      groups: [],
      tax_percent: q.tax_percent,
      freight: q.freight,
      security_deposit: q.security_deposit,
      subtotal: q.subtotal,
      taxable_amount: q.taxable_amount,
      tax_amount: q.tax_amount,
      total_basic_amount: q.total_basic_amount ?? Number(q.taxable_amount) + Number(q.security_deposit),
      total_amount: q.total_amount,
      terms: q.terms,
      payment_terms: q.payment_terms,
      billing_terms: q.billing_terms,
      master_terms_snapshot: q.master_terms_snapshot,
      scope_clauses: q.scope_clauses,
      scope_subtitle: q.scope_subtitle,
      items: q.items,
      item_numbers: [],
    },
  ]
}

function QuotationParts({ q }: { q: Quotation }) {
  const parts = partsOf(q)
  const multi = parts.length > 1
  return (
    <>
      {parts.map((p) => (
        <PartView key={p.part_id} part={p} multi={multi} taxType={q.tax_type} />
      ))}
      {multi && (
        <Card title="Summary">
          <dl className="ml-auto w-full space-y-1 text-sm md:w-96">
            {parts.map((p) => (
              <div key={p.part_id} className="flex justify-between text-slate-600">
                <dt>
                  Part {p.letter}
                  {p.title ? ` · ${p.title}` : ` · ${p.category}`}
                </dt>
                <dd className="tabular-nums text-slate-900">{formatMoney(p.total_amount)}</dd>
              </div>
            ))}
            <div className="border-t border-slate-200 pt-2" />
            {/* BUG-06 (DD-019): the deposit is never inside the basic amount. */}
            <TotalRow label="Total Basic Amount" value={q.taxable_amount} />
            <TotalRow label={q.tax_type} value={q.tax_amount} />
            {Number(q.security_deposit) > 0 && (
              <TotalRow label="Refundable Security Deposit (no GST)" value={q.security_deposit} />
            )}
            <div className="flex justify-between border-t border-slate-200 pt-2 text-base font-semibold text-slate-900">
              <dt>Quotation total</dt>
              <dd className="tabular-nums">{formatMoney(q.total_amount)}</dd>
            </div>
          </dl>
        </Card>
      )}
    </>
  )
}

function PartView({ part: p, multi, taxType }: { part: QuotationPart; multi: boolean; taxType: string }) {
  const of = multi ? ` of part ${p.letter}` : ''
  const groupTitle = (n: number) => p.groups.find((g) => g.group_no === n)?.title
  const items = [...p.items].sort((a, b) => a.position - b.position)
  return (
    <>
      <Card
        title={
          <span>
            {multi ? `Part ${p.letter}` : 'Items'}
            {(multi || p.title) && (
              <span className="ml-2 font-normal text-slate-500">
                {p.title || p.category}
                {multi && p.title ? ` · ${p.category}` : ''}
              </span>
            )}
          </span>
        }
        bodyClassName="p-0"
      >
        <Table>
          <thead>
            <tr>
              <Th>Sr.</Th>
              <Th>Description</Th>
              <Th align="right">Qty</Th>
              <Th align="right">Rate</Th>
              <Th align="right">Duration</Th>
              <Th align="right">Line total</Th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {items.map((i, n) => {
              const title = groupTitle(i.group_no ?? 1)
              const firstOfGroup = n === 0 || (items[n - 1].group_no ?? 1) !== (i.group_no ?? 1)
              return [
                p.groups.length > 1 && firstOfGroup && title ? (
                  <tr key={`${i.item_id}-group`}>
                    <td colSpan={6} className="bg-slate-50 px-3 py-1 text-xs font-semibold text-slate-600">
                      {title}
                    </td>
                  </tr>
                ) : null,
                <tr key={i.item_id}>
                  <Td>{i.sr ?? i.position}</Td>
                  <Td>
                    {i.description}
                    {i.changed && (
                      <span
                        className="ml-2 rounded bg-amber-50 px-1.5 py-0.5 text-xs font-medium text-amber-800 ring-1 ring-inset ring-amber-200"
                        title={`Differs from the default: ${(i.changed_fields ?? []).join(', ')}`}
                      >
                        changed
                      </span>
                    )}
                    {i.origin?.source === 'kit' && (
                      <span className="ml-2 text-xs text-sky-700">Kit{i.origin.kit_name ? `: ${i.origin.kit_name}` : ''}</span>
                    )}
                    {i.origin?.source === 'extra' && <span className="ml-2 text-xs text-sky-700">Extra, charged separately</span>}
                    {i.inclusions && i.inclusions.length > 0 && (
                      <div className="text-xs text-slate-700">
                        along with{' '}
                        {i.inclusions.map((inc, k) => (
                          <span key={`${inc.product_id}-${k}`}>
                            {k > 0 && ', '}
                            {inclusionLabel(inc)}
                            {inc.source === 'extra' && <span className="text-amber-700"> (included extra)</span>}
                            {inc.source === 'swapped' && <span className="text-amber-700"> (swapped)</span>}
                          </span>
                        ))}
                      </div>
                    )}
                    {(i.hsn_code || i.sac_code) && (
                      <div className="text-xs font-medium text-slate-700">
                        {[i.hsn_code && `HSN ${i.hsn_code}`, i.sac_code && `SAC ${i.sac_code}`].filter(Boolean).join(' · ')}
                      </div>
                    )}
                    {i.product_code && <div className="text-xs text-slate-500">{i.product_code}</div>}
                    {i.locations && i.locations.length > 0 && (
                      <div className="text-xs text-slate-600">
                        <span className="bg-yellow-100">{i.locations_title || 'Locations:'}</span> {i.locations.join(' · ')}
                      </div>
                    )}
                    {i.note && (
                      <div className="text-xs text-slate-800">
                        <span className="bg-yellow-100 font-semibold">Note:</span> <span className="bg-yellow-100">{i.note}</span>
                      </div>
                    )}
                    {i.remark && <div className="text-xs italic text-slate-500">Remark: {i.remark}</div>}
                  </Td>
                  <Td align="right">
                    {formatQty(i.quantity)} {i.unit}
                  </Td>
                  <Td align="right">
                    {i.rate === null || i.rate === undefined ? (
                      <span className="text-xs font-medium text-rose-700">Rate blank</span>
                    ) : (
                      formatMoney(i.rate)
                    )}
                  </Td>
                  <Td align="right">
                    {formatQty(i.duration)}
                    {p.category === 'Rental' && (
                      <span className="text-xs text-slate-500"> {i.duration_unit === 'day' ? 'days' : 'months'}</span>
                    )}
                  </Td>
                  <Td align="right">{formatMoney(i.line_total)}</Td>
                </tr>,
              ]
            })}
          </tbody>
        </Table>
        <dl className="ml-auto w-96 space-y-1 px-5 py-4 text-sm">
          {/* BUG-06 (DD-019): the rows and order the PDF prints; the deposit is never in a basic amount. */}
          {totalsRows({
            category: p.category,
            subtotal: p.subtotal,
            freight: p.freight,
            deposit: p.security_deposit,
            taxable: p.taxable_amount,
            tax: p.tax_amount,
            total: p.total_amount,
            taxLabel: `${taxType} @ ${p.tax_percent}%${p.show_tax ? '' : ' (not printed)'}`,
            showTax: true,
            of,
          }).map((row) =>
            row.grand ? (
              <div key={row.label} className="flex justify-between border-t border-slate-200 pt-2 text-base font-semibold text-slate-900">
                <dt>{row.label}</dt>
                <dd className="tabular-nums">{formatMoney(row.value)}</dd>
              </div>
            ) : (
              <TotalRow
                key={row.label}
                label={
                  p.deposit_changed && /deposit/i.test(row.label) ? (
                    <>
                      {row.label}{' '}
                      <span
                        className="rounded bg-amber-50 px-1.5 py-0.5 text-xs font-medium text-amber-800 ring-1 ring-inset ring-amber-200"
                        title={`Computed ${formatMoney(p.deposit_computed ?? 0)} (qty × deposit per unit, lines of 30 days or more)`}
                      >
                        changed
                      </span>
                    </>
                  ) : (
                    row.label
                  )
                }
                value={row.value}
              />
            ),
          )}
        </dl>
        {p.note && <p className="border-t border-slate-100 px-5 py-3 text-sm text-slate-700">Note: {p.note}</p>}
      </Card>

      {(p.terms.length > 0 || p.payment_terms || p.billing_terms) && (
        <Card title={`Terms & Conditions${multi ? ` · Part ${p.letter}` : ''}`}>
          {(p.payment_terms || p.billing_terms) && (
            <p className="mb-3 text-sm text-slate-600">
              Payment: <span className="text-slate-900">{p.payment_terms || '—'}</span> · Billing:{' '}
              <span className="text-slate-900">{p.billing_terms || '—'}</span>
            </p>
          )}
          <ol className="list-decimal space-y-1 pl-5 text-sm">
            {p.terms.map((t, i) => (
              <li key={i}>{t}</li>
            ))}
          </ol>
        </Card>
      )}

      {p.scope_clauses.length > 0 && (
        <Card
          title={`${p.scope_subtitle ? `Scope of Work (${p.scope_subtitle})` : 'Scope of Work'}${multi ? ` · Part ${p.letter}` : ''}`}
        >
          <ol className="list-decimal space-y-1.5 pl-5 text-sm">
            {p.scope_clauses.map((c, i) => (
              <li key={i}>
                {c.text}
                {c.damage_table && c.damage_table.length > 0 && (
                  <div className="mt-2">
                    <DamageTable rows={c.damage_table} note={c.table_note} />
                  </div>
                )}
              </li>
            ))}
          </ol>
        </Card>
      )}
    </>
  )
}

// ---- F23: draft edit details ----------------------------------------------------------

const FIELD_LABELS: Record<string, string> = {
  subject: 'Subject',
  requirement: 'Requirement',
  validity_days: 'Validity (days)',
  tax_percent: 'Tax %',
  tax_type: 'Tax type',
  freight: 'Freight',
  security_deposit: 'Security deposit',
  payment_terms: 'Payment terms',
  billing_terms: 'Billing terms',
  terms: 'Terms',
  scope_clauses: 'Scope',
  items: 'Items',
  // DD-014: part fields ("part_B.note" is shown as "Part B note").
  category: 'Sale type',
  title: 'Title',
  show_tax: 'Print GST',
  note: 'Note',
  groups: 'Groups',
  attendees: 'Attendees',
  body_text: 'Letter body',
  subtotal: 'Subtotal',
  taxable_amount: 'Taxable amount',
  tax_amount: 'Tax',
  total_amount: 'Total',
}

/** "part_B.note" -> ["Part B", "note"]; "part_C" -> ["Part C", ""]; "terms" -> ["", "terms"]. */
function splitField(field: string): [string, string] {
  const m = /^part_([A-H])(?:\.(.+))?$/.exec(field)
  return m ? [`Part ${m[1]}`, m[2] ?? ''] : ['', field]
}

function fieldLabel(field: string) {
  const [part, key] = splitField(field)
  if (!key) return part
  const label = FIELD_LABELS[key] ?? key
  return part ? `${part} ${label.charAt(0).toLowerCase()}${label.slice(1)}` : label
}

function describeValue(rawField: string, value: unknown): string {
  const [part, field] = splitField(rawField)
  if (value === null || value === undefined || value === '') return part && !field ? '(none)' : '—'
  if (part && !field && typeof value === 'object') {
    // An added or removed part: its sale type and title.
    const v = value as { category?: unknown; title?: unknown }
    return [v.category, v.title].filter(Boolean).map(String).join(' · ') || '—'
  }
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  if (field === 'groups' && Array.isArray(value)) {
    return value.map((g: { group_no?: unknown; title?: unknown }) => `${String(g.group_no)}: ${String(g.title ?? '—')}`).join('; ')
  }
  if (field === 'items' && Array.isArray(value)) {
    return value
      .map(
        (i: Record<string, unknown>) =>
          `${String(i.quantity)} × ${String(i.description)} @ ${i.rate === null || i.rate === undefined ? 'blank rate' : String(i.rate)}` +
          (Array.isArray(i.inclusions) && i.inclusions.length
            ? ` (along with ${i.inclusions.map((inc: Record<string, unknown>) => String(inc.inclusion_label || inc.label || inc.name)).join(', ')})`
            : ''),
      )
      .join('; ')
  }
  if (field === 'scope_clauses' && Array.isArray(value)) {
    // DD-013: clauses are {text, damage_table?}; older history rows hold plain strings.
    return value.length
      ? value.map((c: unknown) => (typeof c === 'string' ? c : String((c as { text?: unknown })?.text ?? ''))).join(' | ')
      : '—'
  }
  if (Array.isArray(value)) return value.length ? value.map(String).join(' | ') : '—'
  return String(value)
}

function DraftChanges({ changes }: { changes: QuotationFieldChange[] }) {
  return (
    <ul className="mt-1 space-y-0.5 text-xs">
      {changes.map((c) => (
        <li key={c.field}>
          <span className="font-medium text-slate-700">{fieldLabel(c.field)}:</span>{' '}
          <span className="text-slate-500 line-through">{describeValue(c.field, c.old)}</span> →{' '}
          <span className="text-slate-800">{describeValue(c.field, c.new)}</span>
        </li>
      ))}
    </ul>
  )
}
