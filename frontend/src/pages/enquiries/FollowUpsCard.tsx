import { useState } from 'react'
import { activitiesApi } from '../../api/activities'
import { ACTIVITY_TYPES, type ActivityType } from '../../api/constants'
import type { Activity, Enquiry } from '../../api/types'
import { useAuth } from '../../auth/AuthContext'
import { Button, Card, EmptyState, ErrorBanner, Field, Input, Loading, Modal, Select, StatusBadge, Table, Td, Textarea, Th } from '../../components/ui'
import { isClosed } from '../../lib/enquiry'
import {
  describeLocalInput,
  formatDateTime,
  isoToLocalInput,
  localInputToIso,
  nextWorkingDayAt,
  toLocalInput,
} from '../../lib/format'
import { canWriteActivity } from '../../lib/role'
import { useAction, useAsync } from '../../lib/useAsync'
import { endAfterStart, hasErrors, notInPast, required, type Errors } from '../../lib/validate'

/** Follow-ups, meetings and site visits for one enquiry (PRD §7). */
export function FollowUpsCard({ enquiry, onChanged }: { enquiry: Enquiry; onChanged: () => void }) {
  const { user } = useAuth()
  const list = useAsync(() => activitiesApi.listForEnquiry(enquiry.enquiry_id), [enquiry.enquiry_id])
  const [scheduling, setScheduling] = useState(false)
  const [completing, setCompleting] = useState<Activity | null>(null)
  const canWrite = canWriteActivity(user?.role) && !isClosed(enquiry)

  // Completing a follow-up may schedule the next one and moves the enquiry's "Next follow-up" (DD-007),
  // so reload both the list and the enquiry.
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
                      {a.owner_name ? ` · ${a.owner_name}` : ''}
                    </div>
                    {a.details?.notes && (
                      <div className="mt-0.5 whitespace-pre-wrap text-xs text-slate-500">{a.details.notes}</div>
                    )}
                  </Td>
                  <Td>
                    <StatusBadge status={a.status} />
                  </Td>
                  <Td>
                    {completion ? (
                      <>
                        <div className="text-slate-900">{completion.outcome}</div>
                        {completion.remarks && (
                          <div className="whitespace-pre-wrap text-xs text-slate-500">{completion.remarks}</div>
                        )}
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

function ScheduleModal({ enquiry, onClose, onSaved }: { enquiry: Enquiry; onClose: () => void; onSaved: () => void }) {
  const [type, setType] = useState<ActivityType>('Follow-up')
  const [title, setTitle] = useState(`Call ${enquiry.contact_person || enquiry.customer_name}`)
  // F14: default to the next working day at 11:00, not "now".
  const [startsAt, setStartsAt] = useState(() => toLocalInput(nextWorkingDayAt(1, 11)))
  const [endsAt, setEndsAt] = useState('')
  const [location, setLocation] = useState('')
  const [notes, setNotes] = useState('')
  const [errors, setErrors] = useState<Errors<'title' | 'startsAt' | 'endsAt'>>({})
  const { pending, error, run } = useAction()
  const needsEnd = type !== 'Follow-up'
  // A past start is allowed, because an activity that already happened can be logged (PRD §9). It only warns.
  const [openedAt] = useState(() => Date.now())
  const inPast = !!startsAt && new Date(startsAt).getTime() < openedAt

  async function submit() {
    const found = {
      title: required(title, 'Enter a title'),
      startsAt: required(startsAt, 'Choose the start time'),
      endsAt:
        (needsEnd ? required(endsAt, 'Meetings and site visits need an end time') : undefined) ??
        endAfterStart(startsAt, endsAt),
    }
    setErrors(found)
    if (hasErrors(found)) return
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
          <Button onClick={submit} loading={pending}>
            {inPast ? 'Log activity' : 'Schedule'}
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
        <Field label="Title" required className="col-span-2" error={errors.title}>
          <Input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={240} />
        </Field>
        <Field
          label="Starts"
          required
          error={errors.startsAt}
          warning={inPast ? 'This is in the past — logging a completed activity?' : null}
          hint={describeLocalInput(startsAt)}
        >
          <Input type="datetime-local" value={startsAt} onChange={(e) => setStartsAt(e.target.value)} />
        </Field>
        <Field
          label="Ends"
          required={needsEnd}
          error={errors.endsAt}
          hint={describeLocalInput(endsAt) || (needsEnd ? 'Required for meetings and site visits' : undefined)}
        >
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
  const isFollowUp = activity.activity_type === 'Follow-up'
  // DD-006: Follow-up outcomes come from the Admin-configured list, each with a suggested next date.
  const options = useAsync(() => activitiesApi.outcomes(), [])
  const [outcome, setOutcome] = useState('')
  const [remarks, setRemarks] = useState('')
  const [next, setNext] = useState('')
  const [errors, setErrors] = useState<Errors<'outcome' | 'next'>>({})
  const [minNow] = useState(() => toLocalInput(new Date()))
  const { pending, error, run } = useAction()

  const rule = isFollowUp ? options.data?.outcomes.find((o) => o.label === outcome) : undefined
  const nextRequired = !!rule?.requires_next_follow_up
  const showNext = !isFollowUp || !rule || rule.requires_next_follow_up

  function chooseOutcome(label: string) {
    setOutcome(label)
    const chosen = options.data?.outcomes.find((o) => o.label === label)
    // Pre-fill the suggested date. The user may change it.
    setNext(chosen?.suggested_next_at ? isoToLocalInput(chosen.suggested_next_at) : '')
  }

  async function submit() {
    const found = {
      outcome: required(outcome, 'Choose an outcome'),
      next:
        (nextRequired ? required(next, 'Choose the next follow-up date') : undefined) ??
        (showNext ? notInPast(next, 'The next follow-up must be in the future') : undefined),
    }
    setErrors(found)
    if (hasErrors(found)) return
    const saved = await run(() =>
      activitiesApi.complete(activity.activity_id, {
        outcome: outcome.trim(),
        remarks: remarks.trim() || undefined,
        next_follow_up_at: showNext && next ? localInputToIso(next) : undefined,
      }),
    )
    if (saved) onSaved()
  }

  const days = rule?.next_in_working_days
  const nextHint = days
    ? `Suggested: ${days} working day${days === 1 ? '' : 's'} later. A new follow-up is scheduled for this time.`
    : 'A new follow-up is scheduled for this time. Leave empty if none is needed.'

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
          <Button variant="success" onClick={submit} loading={pending}>
            Mark completed
          </Button>
        </>
      }
    >
      <p className="text-sm text-slate-600">
        <span className="font-medium text-slate-900">{activity.title}</span> · {formatDateTime(activity.starts_at)}
      </p>
      <ErrorBanner error={error ?? options.error} />
      {isFollowUp ? (
        <Field label="Outcome" required error={errors.outcome}>
          <Select
            value={outcome}
            onChange={(e) => chooseOutcome(e.target.value)}
            options={(options.data?.outcomes ?? []).map((o) => o.label)}
            placeholder={options.loading ? 'Loading…' : 'Select…'}
            autoFocus
          />
        </Field>
      ) : (
        <Field label="Outcome" required error={errors.outcome} hint="What came out of it, e.g. “Demo given”.">
          <Input value={outcome} onChange={(e) => setOutcome(e.target.value)} maxLength={160} autoFocus />
        </Field>
      )}
      <Field label="Remarks">
        <Textarea value={remarks} onChange={(e) => setRemarks(e.target.value)} rows={2} />
      </Field>
      {showNext && (
        <Field
          label="Next follow-up"
          required={nextRequired}
          error={errors.next}
          hint={describeLocalInput(next) ? `${describeLocalInput(next)}. ${nextHint}` : nextHint}
        >
          <Input type="datetime-local" value={next} min={minNow} onChange={(e) => setNext(e.target.value)} />
        </Field>
      )}
      {isFollowUp && rule && !rule.requires_next_follow_up && (
        <p className="text-sm text-slate-600">No further follow-up is scheduled for this outcome.</p>
      )}
    </Modal>
  )
}
