import { Link } from 'react-router-dom'
import { quotationsApi } from '../../api/quotations'
import { useAuth } from '../../auth/AuthContext'
import { Card, EmptyState, ErrorBanner, Loading, PageHeader, Table, Td, Th } from '../../components/ui'
import { daysSince, formatMoney } from '../../lib/format'
import { isOwnSubmission } from '../../lib/quotation'
import { useAsync } from '../../lib/useAsync'

/** Quotations waiting for a manager's decision. */
export function ApprovalsPage() {
  const { user } = useAuth()
  const { data, error, loading } = useAsync(() => quotationsApi.list({ status: 'Pending Approval' }))
  const pending = (data ?? []).filter((q) => q.approval_status === 'Pending')

  return (
    <>
      <PageHeader
        title="Quotation approvals"
        subtitle="Open a quotation to approve or reject it. Quotations you submitted need another approver."
      />
      <ErrorBanner error={error} className="mb-4" />
      <Card bodyClassName="p-0">
        {loading ? (
          <div className="px-4">
            <Loading />
          </div>
        ) : pending.length === 0 ? (
          <div className="p-4">
            <EmptyState title="Nothing waiting for approval" />
          </div>
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Quotation</Th>
                <Th>Customer</Th>
                <Th>Subject</Th>
                <Th>Category</Th>
                <Th>Submitted by</Th>
                <Th align="right">Total</Th>
                <Th align="right">Age</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {pending.map((q) => (
                <tr key={q.quotation_id} className="hover:bg-slate-50">
                  <Td>
                    <Link to={`/quotations/${q.quotation_id}`} className="font-medium text-indigo-600 hover:underline">
                      {q.quotation_number}
                    </Link>
                  </Td>
                  <Td>{q.customer_name}</Td>
                  <Td>{q.subject}</Td>
                  <Td>{q.category}</Td>
                  <Td>
                    {q.submitted_by_name ?? q.created_by_name ?? '—'}
                    {isOwnSubmission(q, user?.user_id) && (
                      <div className="text-xs font-medium text-amber-700">Yours: another approver must decide</div>
                    )}
                  </Td>
                  <Td align="right">{formatMoney(q.total_amount)}</Td>
                  <Td align="right">{daysSince(q.created_at)} d</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
    </>
  )
}
