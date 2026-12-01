import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ordersApi } from '../../api/orders'
import type { SorStatus } from '../../api/constants'
import { Card, EmptyState, ErrorBanner, Loading, PageHeader, StatusBadge, Table, Td, Th } from '../../components/ui'
import { daysSince, formatDateTime, formatMoney, toNumber } from '../../lib/format'
import { useAsync } from '../../lib/useAsync'
import { useUserNames } from '../../lib/useUserNames'

const TABS: { label: string; status: SorStatus }[] = [
  { label: 'Pending review', status: 'Pending Review' },
  { label: 'Approved', status: 'Approved' },
  { label: 'Rejected', status: 'Rejected' },
]

/** Store's SOR review queue (PRD §13–14), oldest first. */
export function SorQueuePage() {
  const [tab, setTab] = useState<SorStatus>('Pending Review')
  const { data, error, loading } = useAsync(() => ordersApi.sors({ status: tab }), [tab])
  const nameOf = useUserNames()
  const rows = [...(data ?? [])].sort((a, b) => a.created_at.localeCompare(b.created_at))

  return (
    <>
      <PageHeader title="SOR review" subtitle="Approve a Sales Order Request in full, or reject it with a reason." />
      <div className="mb-4 flex gap-1 border-b border-slate-200">
        {TABS.map((t) => (
          <button
            key={t.status}
            type="button"
            onClick={() => setTab(t.status)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${
              tab === t.status ? 'border-indigo-600 text-indigo-700' : 'border-transparent text-slate-500 hover:text-slate-700'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>
      <ErrorBanner error={error} className="mb-4" />
      <Card bodyClassName="p-0">
        {loading ? (
          <div className="px-4">
            <Loading />
          </div>
        ) : rows.length === 0 ? (
          <div className="p-4">
            <EmptyState title={tab === 'Pending Review' ? 'No SORs waiting for review' : 'Nothing here'} />
          </div>
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>SOR</Th>
                <Th>Status</Th>
                <Th>Items</Th>
                <Th align="right">Basic value</Th>
                <Th>Submitted by</Th>
                <Th>Submitted</Th>
                <Th align="right">Ageing</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {rows.map((s) => {
                const value = s.payload.items.reduce((sum, i) => sum + toNumber(i.quantity) * toNumber(i.rate), 0)
                const age = daysSince(s.created_at)
                return (
                  <tr key={s.record_id} className="hover:bg-slate-50">
                    <Td>
                      <Link to={`/store/sor/${s.record_id}`} className="font-medium text-indigo-600 hover:underline">
                        {s.payload.sor_number}
                      </Link>
                      {s.payload.previous_sor_id && <div className="text-xs text-amber-700">Resubmitted after rejection</div>}
                    </Td>
                    <Td>
                      <StatusBadge status={s.status} />
                    </Td>
                    <Td>
                      <div className="max-w-xs truncate">{s.payload.items.map((i) => i.description).join(', ')}</div>
                    </Td>
                    <Td align="right">
                      {formatMoney(value)}
                      {s.payload.quotation_totals?.total_amount && (
                        <div className="text-xs text-slate-500">
                          Total {formatMoney(s.payload.quotation_totals.total_amount)} incl. GST
                        </div>
                      )}
                    </Td>
                    <Td>{nameOf(s.created_by, s.created_by_name)}</Td>
                    <Td>{formatDateTime(s.created_at)}</Td>
                    <Td align="right" className={age >= 2 && tab === 'Pending Review' ? 'font-medium text-rose-600' : ''}>
                      {age} d
                    </Td>
                  </tr>
                )
              })}
            </tbody>
          </Table>
        )}
      </Card>
    </>
  )
}
