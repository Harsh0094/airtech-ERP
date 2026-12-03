import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { enquiriesApi } from '../../api/enquiries'
import type { Enquiry } from '../../api/types'
import { useAuth } from '../../auth/AuthContext'
import { AssignModal } from '../../components/AssignModal'
import { Timeline } from '../../components/Timeline'
import { Button, Card, DescriptionList, EmptyState, ErrorBanner, Loading, PageHeader, StatusBadge } from '../../components/ui'
import { displayMobile } from '../../lib/contact'
import { STATUS_SOURCE_LABELS, isClosed } from '../../lib/enquiry'
import { formatDateTime } from '../../lib/format'
import { canAssign, isStore } from '../../lib/role'
import { useAsync } from '../../lib/useAsync'
import { useUserNames } from '../../lib/useUserNames'
import { FollowUpsCard } from './FollowUpsCard'
import { OrdersCard } from './OrdersCard'
import { QuotationsCard } from './QuotationsCard'

export function EnquiryDetailPage() {
  const { id = '' } = useParams()
  const { user } = useAuth()
  const nameOf = useUserNames()
  const enquiry = useAsync(() => enquiriesApi.get(id), [id])
  const history = useAsync(() => enquiriesApi.statusHistory(id), [id])
  const assignments = useAsync(() => enquiriesApi.assignmentHistory(id), [id])
  const [assigning, setAssigning] = useState<Enquiry | null>(null)

  /** Workflow actions change the enquiry status server-side; refresh what depends on it. */
  const refresh = () => {
    void enquiry.reload()
    void history.reload()
  }

  if (enquiry.loading && !enquiry.data) return <Loading />
  if (enquiry.error && !enquiry.data)
    return (
      <>
        <PageHeader title="Enquiry" />
        <ErrorBanner error={enquiry.error} />
        <Link to="/enquiries" className="mt-4 inline-block text-sm text-indigo-600 hover:underline">
          ← Back to enquiries
        </Link>
      </>
    )
  const e = enquiry.data!

  return (
    <>
      <PageHeader
        title={
          <span className="flex items-center gap-3">
            {e.enquiry_number} <StatusBadge status={e.status} />
          </span>
        }
        subtitle={
          <>
            <Link to="/enquiries" className="text-indigo-600 hover:underline">
              Enquiries
            </Link>{' '}
            / {e.customer_name}
            {e.company_name ? ` · ${e.company_name}` : ''}
          </>
        }
        actions={
          canAssign(user?.role) &&
          !isClosed(e) && (
            <Button variant="secondary" onClick={() => setAssigning(e)}>
              {e.assigned_to_user_id ? 'Reassign' : 'Assign'}
            </Button>
          )
        }
      />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          <Card title="Details">
            <DescriptionList
              items={[
                { label: 'Company name', value: e.customer_name },
                // Enquiries saved before DD-016 may carry a separate company name.
                ...(e.company_name ? [{ label: 'Company (earlier field)', value: e.company_name }] : []),
                {
                  label: 'Kind Attn.',
                  value: [e.contact_person, e.contact_designation].filter(Boolean).join(', ') || null,
                },
                { label: 'Mobile', value: displayMobile(e.phone, e.phone_country_code) || null },
                { label: 'Landline', value: e.landline_number },
                { label: 'Email', value: e.email },
                { label: 'Source', value: e.source },
                { label: 'Type', value: e.enquiry_type },
                { label: 'Category', value: e.enquiry_category },
                {
                  label: 'Owner',
                  value: e.assigned_to_name ?? <span className="text-amber-700">Unassigned</span>,
                },
                {
                  label: 'Billing address',
                  value: e.address ? <span className="whitespace-pre-wrap">{e.address}</span> : null,
                },
                {
                  label: 'Site',
                  value:
                    e.site_name || e.site_address ? (
                      <span className="whitespace-pre-wrap">{[e.site_name, e.site_address].filter(Boolean).join('\n')}</span>
                    ) : null,
                },
                { label: 'Next follow-up', value: formatDateTime(e.next_follow_up_at) },
                { label: 'Created', value: `${formatDateTime(e.created_at)} by ${e.created_by_name ?? '—'}` },
                ...(e.won_at ? [{ label: 'Won on', value: formatDateTime(e.won_at) }] : []),
                ...(e.status === 'Lost'
                  ? [
                      {
                        label: 'Lost',
                        value: (
                          <span className="whitespace-pre-wrap">
                            {[e.lost_reason, e.lost_reason_details].filter(Boolean).join(': ')}
                            {e.lost_at ? ` (${formatDateTime(e.lost_at)})` : ''}
                          </span>
                        ),
                      },
                    ]
                  : []),
              ]}
            />
            <div className="mt-4 border-t border-slate-100 pt-3">
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Requirement</p>
              <p className="mt-1 whitespace-pre-wrap text-sm text-slate-900">{e.requirement}</p>
              {e.remarks && <p className="mt-2 whitespace-pre-wrap text-sm text-slate-600">{e.remarks}</p>}
            </div>
          </Card>

          {!isStore(user?.role) && <FollowUpsCard enquiry={e} onChanged={refresh} />}
          <QuotationsCard enquiry={e} />
          <OrdersCard enquiry={e} onChanged={refresh} />
        </div>

        <div className="space-y-6">
          <Card title="Status history">
            <ErrorBanner error={history.error} />
            {history.loading && !history.data ? (
              <Loading />
            ) : !history.data?.length ? (
              <EmptyState title="No status changes recorded" />
            ) : (
              <Timeline
                entries={history.data.map((h, i) => ({
                  key: `${h.changed_at}-${i}`,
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
                  meta: (
                    <>
                      {formatDateTime(h.changed_at)} · {nameOf(h.changed_by_user_id, h.changed_by_name)}
                      {h.source && <> · {STATUS_SOURCE_LABELS[h.source] ?? h.source}</>}
                    </>
                  ),
                  body: h.reason,
                  tone: /Lost|Rejected/.test(h.new_status) ? 'danger' : h.new_status === 'Won' ? 'success' : 'default',
                }))}
              />
            )}
          </Card>

          <Card title="Assignment history">
            <ErrorBanner error={assignments.error} />
            {!assignments.data?.length ? (
              <p className="text-sm text-slate-500">{assignments.loading ? 'Loading…' : 'Never assigned.'}</p>
            ) : (
              <Timeline
                entries={assignments.data.map((a, i) => ({
                  key: `${a.assigned_at}-${i}`,
                  title: (
                    <>
                      {a.previous_owner_id ? `${nameOf(a.previous_owner_id, a.previous_owner_name)} → ` : 'Assigned to '}
                      {nameOf(a.new_owner_id, a.new_owner_name)}
                    </>
                  ),
                  meta: `${formatDateTime(a.assigned_at)} · by ${nameOf(a.assigned_by_user_id, a.assigned_by_name)}`,
                }))}
              />
            )}
          </Card>
        </div>
      </div>

      {assigning && <AssignModal
        enquiry={assigning}
        onClose={() => setAssigning(null)}
        onAssigned={(updated) => {
          enquiry.setData(updated)
          setAssigning(null)
          void assignments.reload()
        }}
      />}
    </>
  )
}
