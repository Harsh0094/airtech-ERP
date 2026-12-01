import { useState } from 'react'
import { activitiesApi } from '../../api/activities'
import { ACTIVITY_TYPES, type ActivityType } from '../../api/constants'
import type { Activity, Enquiry } from '../../api/types'
import { useAuth } from '../../auth/AuthContext'
import { Button, Card, EmptyState, ErrorBanner, Field, Input, Loading, Modal, Select, StatusBadge, Table, Td, Textarea, Th } from '../../components/ui'
import { isClosed } from '../../lib/enquiry'
import { formatDateTime, localInputToIso, toLocalInput } from '../../lib/format'
import { canWriteActivity } from '../../lib/role'
import { useAction, useAsync } from '../../lib/useAsync'

const inHours = (h: number) => toLocalInput(new Date(Date.now() + h * 3_600_000))

/** Follow-ups, meetings and site visits for one enquiry (PRD §7). */
export function FollowUpsCard({ enquiry, onChanged }: { enquiry: Enquiry; onChanged: () => void }) {
  const { user } = useAuth()
  const list = useAsync(() => activitiesApi.listForEnquiry(enquiry.enquiry_id), [enquiry.enquiry_id])
  const [scheduling, setScheduling] = useState(false)
  const [completing, setCompleting] = useState<Activity | null>(null)
  const canWrite = canWriteActivity(user?.role) && !isClosed(enquiry)

  const done = () => {
    void list.reload()
    onChanged()
  }

  const activities = [...(list.data ?? [])].sort((a, b) => a.starts_at.localeCompare(b.starts_at))

  return (
    <Card
      title="Follow-ups & meetings"
      actions={
        canWrite && (
          <Button size="sm" onClick={() => setScheduling(true)}>
            + Schedule
          </Button>
        )
      }
      bodyClassName="p-0"
    >
      {list.error && <ErrorBanner error={list.error} className="m-4" />}
      {list.loading && !list.data ? (
        <div className="px-5">
          <Loading />
        </div>
      ) : activities.length === 0 ? (
        <div className="p-4">
          <EmptyState title="Nothing scheduled yet" />
        </div>
      ) : (
        <Table>
          <thead>
            <tr>
              <Th>When</Th>
              <Th>Activity</Th>
              <Th>Status</Th>
              <Th>Outcome</Th>
              <Th />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {activities.map((a) => {
              const overdue = a.status === 'Scheduled' && new Date(a.starts_at) < new Date()
              const completion = a.details?.completion_history?.at(-1)
              return (
                <tr key={a.activity_id} className={overdue ? 'bg-rose-50/60' : ''}>
                  <Td className={overdue ? 'font-medium text-rose-700' : ''}>
                    {formatDateTime(a.starts_at)}
                    {overdue && <div className="text-xs">Overdue</div>}
                  </Td>
                  <Td>
                    <div className="font-medium text-slate-900">{a.title}</div>
                    <div className="text-xs text-slate-500">
                      {a.activity_type}
                      {a.details?.location ? ` · ${a.details.location}` : ''}
                    </div>
                    {a.details?.notes && <div className="mt-0.5 text-xs text-slate-500">{a.details.notes}</div>}
                  </Td>
                  <Td>
                    <StatusBadge status={a.status} />
                  </Td>
                  <Td>
                    {completion ? (
                      <>
                        <div className="text-slate-900">{completion.outcome}</div>
                        {completion.remarks && <div className="text-xs text-slate-500">{completion.remarks}</div>}
                        {completion.next_follow_up_at && (
                          <div className="text-xs text-slate-500">Next: {formatDateTime(completion.next_follow_up_at)}</div>
                        )}
                      </>
                    ) : (
                      '—'
                    )}
                  </Td>
                  <Td align="right">
                    {canWrite && a.status === 'Scheduled' && (
                      <Button size="sm" variant="secondary" onClick={() => setCompleting(a)}>
                        Complete
                      </Button>
                    )}
                  </Td>
                </tr>
              )
            })}
          </tbody>
        </Table>
      )}

      {scheduling && (
        <ScheduleModal
          enquiry={enquiry}
          onClose={() => setScheduling(false)}
          onSaved={() => {
            setScheduling(false)
            done()
          }}
        />
      )}
      {completing && (
        <CompleteModal
          activity={completing}
          onClose={() => setCompleting(null)}
          onSaved={() => {
            setCompleting(null)
            done()
          }}
        />
      )}
    </Card>
  )
}

function ScheduleModal({
  enquiry,
  onClose,
  onSaved,
  initial,
}: {
  enquiry: Enquiry
  onClose: () => void
  onSaved: () => void
  initial?: { title: string; startsAt: string }
}) {
  const [type, setType] = useState<ActivityType>('Follow-up')
  const [title, setTitle] = useState(initial?.title ?? `Call ${enquiry.contact_person || enquiry.customer_name}`)
  const [startsAt, setStartsAt] = useState(initial?.startsAt ?? inHours(1))
  const [endsAt, setEndsAt] = useState('')
  const [location, setLocation] = useState('')
  const [notes, setNotes] = useState('')
  const { pending, error, run } = useAction()
  const needsEnd = type !== 'Follow-up'

  async function submit() {
    const saved = await run(() =>
      activitiesApi.create({
        enquiry_id: enquiry.enquiry_id,
        activity_type: type,
        title: title.trim(),
        starts_at: localInputToIso(startsAt),
        ends_at: endsAt ? localInputToIso(endsAt) : undefined,
        location: location.trim() || undefined,
        notes: notes.trim() || undefined,
      }),
    )
    if (saved) onSaved()
  }

  return (
    <Modal
      open
      title="Schedule activity"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} loading={pending} disabled={!title.trim() || !startsAt}>
            Schedule
          </Button>
        </>
      }
    >
      <ErrorBanner error={error} />
      <div className="grid grid-cols-2 gap-4">
        <Field label="Type" required>
          <Select value={type} onChange={(e) => setType(e.target.value as ActivityType)} options={ACTIVITY_TYPES} />
        </Field>
        <Field label="Location">
          <Input value={location} onChange={(e) => setLocation(e.target.value)} />
        </Field>
        <Field label="Title" required className="col-span-2">
          <Input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={240} />
        </Field>
        <Field label="Starts" required>
          <Input type="datetime-local" value={startsAt} onChange={(e) => setStartsAt(e.target.value)} />
        </Field>
        <Field label="Ends" required={needsEnd} hint={needsEnd ? 'Required for meetings and site visits' : undefined}>
          <Input type="datetime-local" value={endsAt} onChange={(e) => setEndsAt(e.target.value)} />
        </Field>
        <Field label="Notes" className="col-span-2">
          <Textarea value={notes} onChange={(e) => setNotes(e.target.value)} rows={2} />
        </Field>
      </div>
    </Modal>
  )
}

function CompleteModal({ activity, onClose, onSaved }: { activity: Activity; onClose: () => void; onSaved: () => void }) {
  const [outcome, setOutcome] = useState('')
  const [remarks, setRemarks] = useState('')
  // Suggested next follow-up: two days out at the same time; the user may change or clear it.
  const [next, setNext] = useState(inHours(48))
  const { pending, error, run } = useAction()

  async function submit() {
    const saved = await run(() =>
      activitiesApi.complete(activity.activity_id, {
        outcome: outcome.trim(),
        remarks: remarks.trim() || undefined,
        next_follow_up_at: next ? localInputToIso(next) : undefined,
      }),
    )
    if (saved) onSaved()
  }

  return (
    <Modal
      open
      title="Complete activity"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="success" onClick={submit} loading={pending} disabled={!outcome.trim()}>
            Mark completed
          </Button>
        </>
      }
    >
      <p className="text-sm text-slate-600">
        <span className="font-medium text-slate-900">{activity.title}</span> · {formatDateTime(activity.starts_at)}
      </p>
      <ErrorBanner error={error} />
      <Field label="Outcome" required hint="What came out of it, e.g. “Quotation requested”.">
        <Input value={outcome} onChange={(e) => setOutcome(e.target.value)} maxLength={160} autoFocus />
      </Field>
      <Field label="Remarks">
        <Textarea value={remarks} onChange={(e) => setRemarks(e.target.value)} rows={2} />
      </Field>
      <Field label="Next follow-up" hint="Suggested two days from now. Clear it if none is needed.">
        <Input type="datetime-local" value={next} onChange={(e) => setNext(e.target.value)} />
      </Field>
    </Modal>
  )
}
