import { Link, useNavigate } from 'react-router-dom'
import { quotationsApi } from '../../api/quotations'
import type { Enquiry } from '../../api/types'
import { useAuth } from '../../auth/AuthContext'
import { Button, Card, EmptyState, ErrorBanner, Loading, StatusBadge, Table, Td, Th } from '../../components/ui'
import { isClosed } from '../../lib/enquiry'
import { formatDate, formatMoney } from '../../lib/format'
import { isEditable, quotationStatusLabel } from '../../lib/quotation'
import { canWriteQuotation } from '../../lib/role'
import { useAsync } from '../../lib/useAsync'

export function QuotationsCard({ enquiry }: { enquiry: Enquiry }) {
  const { user } = useAuth()
  const navigate = useNavigate()
  const list = useAsync(() => quotationsApi.list({ enquiry_id: enquiry.enquiry_id }), [enquiry.enquiry_id])

  return (
    <Card
      title="Quotations"
      actions={
        canWriteQuotation(user?.role) &&
        !isClosed(enquiry) && (
          <Button size="sm" onClick={() => navigate(`/quotations/new?enquiry=${enquiry.enquiry_id}`)}>
            + New quotation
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
      ) : !list.data?.length ? (
        <div className="p-4">
          <EmptyState title="No quotations yet" />
        </div>
      ) : (
        <Table>
          <thead>
            <tr>
              <Th>Number</Th>
              <Th>Subject</Th>
              <Th>Status</Th>
              <Th>Approval</Th>
              <Th align="right">Total</Th>
              <Th>Date</Th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {list.data.map((q) => (
              <tr key={q.quotation_id} className="hover:bg-slate-50">
                <Td>
                  <Link to={`/quotations/${q.quotation_id}`} className="font-medium text-indigo-600 hover:underline">
                    {q.quotation_number}
                  </Link>
                  {canWriteQuotation(user?.role) && isEditable(q) && (
                    <Link to={`/quotations/${q.quotation_id}/edit`} className="ml-2 text-xs text-slate-500 hover:text-indigo-600 hover:underline">
                      Edit
                    </Link>
                  )}
                </Td>
                <Td>{q.subject}</Td>
                <Td>
                  <StatusBadge status={quotationStatusLabel(q)} />
                </Td>
                <Td>
                  <StatusBadge status={q.approval_status} />
                </Td>
                <Td align="right">{formatMoney(q.total_amount)}</Td>
                <Td>{formatDate(q.quotation_date ?? q.created_at)}</Td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
    </Card>
  )
}
