import { useState } from 'react'
import { Link } from 'react-router-dom'
import { enquiriesApi } from '../../api/enquiries'
import type { Enquiry } from '../../api/types'
import { AssignModal } from '../../components/AssignModal'
import { Button, Card, EmptyState, ErrorBanner, Loading, Notice, PageHeader, StatusBadge, Table, Td, Th } from '../../components/ui'
import { daysSince, formatDateTime } from '../../lib/format'
import { isUnassigned } from '../../lib/enquiry'
import { useAsync } from '../../lib/useAsync'

/** Central queue of open, unassigned enquiries (PRD §6). No auto-assignment. */
export function AssignmentsPage() {
  const { data, error, loading, setData } = useAsync(() => enquiriesApi.list())
  const [target, setTarget] = useState<Enquiry | null>(null)
  const [done, setDone] = useState<string | null>(null)

  const queue = (data ?? []).filter(isUnassigned).sort((a, b) => a.created_at.localeCompare(b.created_at))

  function onAssigned(updated: Enquiry) {
    setData((list) => (list ?? []).map((e) => (e.enquiry_id === updated.enquiry_id ? updated : e)))
    setDone(`${updated.enquiry_number} assigned to ${updated.assigned_to_name ?? 'the selected user'}.`)
    setTarget(null)
  }

  return (
    <>
      <PageHeader title="Unassigned queue" subtitle="Open enquiries waiting for an owner, oldest first." />
      <div className="space-y-4">
        {done && <Notice tone="success">{done}</Notice>}
        <ErrorBanner error={error} />
        <Card bodyClassName="p-0">
          {loading ? (
            <div className="px-4">
              <Loading />
            </div>
          ) : queue.length === 0 ? (
            <div className="p-4">
              <EmptyState title="The queue is empty">Every open enquiry has an owner.</EmptyState>
            </div>
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>Enquiry</Th>
                  <Th>Customer</Th>
                  <Th>Type / category</Th>
                  <Th>Status</Th>
                  <Th>Created by</Th>
                  <Th>Waiting</Th>
                  <Th />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {queue.map((e) => (
                  <tr key={e.enquiry_id} className="hover:bg-slate-50">
                    <Td>
                      <Link to={`/enquiries/${e.enquiry_id}`} className="font-medium text-indigo-600 hover:underline">
                        {e.enquiry_number}
                      </Link>
                      <div className="text-xs text-slate-500">{formatDateTime(e.created_at)}</div>
                    </Td>
                    <Td>
                      <div className="font-medium text-slate-900">{e.customer_name}</div>
                      <div className="line-clamp-1 max-w-xs text-xs text-slate-500">{e.requirement}</div>
                    </Td>
                    <Td>
                      <div>{e.enquiry_type}</div>
                      <div className="text-xs text-slate-500">{e.enquiry_category}</div>
                    </Td>
                    <Td>
                      <StatusBadge status={e.status} />
                    </Td>
                    <Td>{e.created_by_name ?? '—'}</Td>
                    <Td>{daysSince(e.created_at)} d</Td>
                    <Td align="right">
                      <Button size="sm" onClick={() => setTarget(e)}>
                        Assign
                      </Button>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </Card>
      </div>
      {target && <AssignModal enquiry={target} onClose={() => setTarget(null)} onAssigned={onAssigned} />}
    </>
  )
}
