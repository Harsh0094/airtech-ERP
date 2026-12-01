import { Link } from 'react-router-dom'
import { ordersApi } from '../../api/orders'
import { Card, EmptyState, ErrorBanner, Loading, PageHeader, StatusBadge, Table, Td, Th } from '../../components/ui'
import { formatDate, formatQty } from '../../lib/format'
import { sorProgress } from '../../lib/quantities'
import { useAsync } from '../../lib/useAsync'

/** Approved SORs with quantities still to deliver (PRD §16). */
export function DeliveriesPage() {
  const { data, error, loading } = useAsync(async () => {
    const [approved, partial, delivered] = await Promise.all([
      ordersApi.sors({ status: 'Approved' }),
      ordersApi.sors({ status: 'Partially Delivered' }),
      ordersApi.sors({ status: 'Delivered' }),
    ])
    return { open: [...partial, ...approved], delivered: delivered.slice(0, 20) }
  })

  return (
    <>
      <PageHeader title="Deliveries" subtitle="Open a SOR to record a partial or final delivery." />
      <ErrorBanner error={error} className="mb-4" />
      {loading ? (
        <Loading />
      ) : (
        <div className="space-y-6">
          <Card title="To deliver" bodyClassName="p-0">
            {!data?.open.length ? (
              <div className="p-4">
                <EmptyState title="Nothing waiting for delivery" />
              </div>
            ) : (
              <SorProgressTable sors={data.open} />
            )}
          </Card>
          <Card title="Recently delivered" bodyClassName="p-0">
            {!data?.delivered.length ? (
              <div className="p-4">
                <EmptyState title="No completed deliveries yet" />
              </div>
            ) : (
              <SorProgressTable sors={data.delivered} />
            )}
          </Card>
        </div>
      )}
    </>
  )
}

function SorProgressTable({ sors }: { sors: Awaited<ReturnType<typeof ordersApi.sors>> }) {
  return (
    <Table>
      <thead>
        <tr>
          <Th>SOR</Th>
          <Th>Status</Th>
          <Th align="right">Ordered</Th>
          <Th align="right">Delivered</Th>
          <Th align="right">Remaining</Th>
          <Th>Last delivery</Th>
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-100 bg-white">
        {sors.map((s) => {
          const p = sorProgress(s)
          const sum = (key: 'ordered' | 'delivered' | 'remaining') => p.reduce((t, i) => t + i[key], 0)
          const last = s.payload.deliveries.at(-1)
          return (
            <tr key={s.record_id} className="hover:bg-slate-50">
              <Td>
                <Link to={`/store/sor/${s.record_id}`} className="font-medium text-indigo-600 hover:underline">
                  {s.payload.sor_number}
                </Link>
                <div className="max-w-xs truncate text-xs text-slate-500">{s.payload.items.map((i) => i.description).join(', ')}</div>
              </Td>
              <Td>
                <StatusBadge status={s.status} />
              </Td>
              <Td align="right">{formatQty(sum('ordered'))}</Td>
              <Td align="right">{formatQty(sum('delivered'))}</Td>
              <Td align="right" className="font-medium">
                {formatQty(sum('remaining'))}
              </Td>
              <Td>{formatDate(last?.delivered_at)}</Td>
            </tr>
          )
        })}
      </tbody>
    </Table>
  )
}
