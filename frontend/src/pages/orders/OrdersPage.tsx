import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import { ORDER_STAGE_STATUSES } from '../../api/constants'
import { enquiriesApi } from '../../api/enquiries'
import { ordersApi } from '../../api/orders'
import { quotationsApi } from '../../api/quotations'
import type { PurchaseDocument, Quotation, Sor } from '../../api/types'
import { Card, EmptyState, ErrorBanner, Loading, PageHeader, StatusBadge, Table, Td, Th } from '../../components/ui'
import { formatDate, formatMoney } from '../../lib/format'
import { useAsync } from '../../lib/useAsync'

/** Won enquiries and those moving through PO/WO, SOR and delivery (PRD §11). */
export function OrdersPage() {
  const { data, error, loading } = useAsync(async () => {
    const [enquiries, sors, docs, won] = await Promise.all([
      enquiriesApi.list(),
      ordersApi.sors(),
      ordersApi.purchaseDocuments(),
      quotationsApi.list({ status: 'Won' }),
    ])
    return { enquiries, sors, docs, won }
  })

  const rows = useMemo(() => {
    if (!data) return []
    const byEnquiry = <T,>(list: T[], key: (x: T) => string) => {
      const map = new Map<string, T>()
      for (const x of list) if (!map.has(key(x))) map.set(key(x), x) // lists are newest first
      return map
    }
    const sor = byEnquiry<Sor>(data.sors, (s) => s.payload.enquiry_id)
    const doc = byEnquiry<PurchaseDocument>(data.docs, (d) => d.payload.enquiry_id)
    const quote = byEnquiry<Quotation>(data.won, (q) => q.enquiry_id)
    return data.enquiries
      .filter((e) => ORDER_STAGE_STATUSES.includes(e.status))
      .map((e) => ({ e, sor: sor.get(e.enquiry_id), doc: doc.get(e.enquiry_id), quote: quote.get(e.enquiry_id) }))
  }, [data])

  return (
    <>
      <PageHeader title="Won & orders" subtitle="Enquiries from customer confirmation through to delivery." />
      <ErrorBanner error={error} className="mb-4" />
      <Card bodyClassName="p-0">
        {loading ? (
          <div className="px-4">
            <Loading />
          </div>
        ) : rows.length === 0 ? (
          <div className="p-4">
            <EmptyState title="No confirmed or won enquiries yet" />
          </div>
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Enquiry</Th>
                <Th>Customer</Th>
                <Th>Enquiry status</Th>
                <Th>PO / WO</Th>
                <Th align="right">Quotation amount</Th>
                <Th>SOR</Th>
                <Th>SOR / order status</Th>
                <Th>Last delivery</Th>
                <Th>Won on</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {rows.map(({ e, sor, doc, quote }) => (
                <tr key={e.enquiry_id} className="hover:bg-slate-50">
                  <Td>
                    <Link to={`/enquiries/${e.enquiry_id}`} className="font-medium text-indigo-600 hover:underline">
                      {e.enquiry_number}
                    </Link>
                  </Td>
                  <Td>{e.customer_name}</Td>
                  <Td>
                    <StatusBadge status={e.status} />
                  </Td>
                  <Td>{doc ? `${doc.payload.document_type} ${doc.payload.document_number}` : '—'}</Td>
                  <Td align="right">{quote ? formatMoney(quote.total_amount) : '—'}</Td>
                  <Td>
                    {sor ? (
                      <Link to={`/sor/${sor.record_id}`} className="text-indigo-600 hover:underline">
                        {sor.payload.sor_number}
                      </Link>
                    ) : (
                      '—'
                    )}
                  </Td>
                  <Td>
                    <StatusBadge status={sor?.status} />
                  </Td>
                  <Td>{formatDate(sor?.payload.deliveries.at(-1)?.delivered_at)}</Td>
                  <Td>{formatDate(e.won_at)}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
    </>
  )
}
