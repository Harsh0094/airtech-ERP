import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ENQUIRY_STATUSES } from '../../api/constants'
import { enquiriesApi } from '../../api/enquiries'
import { useAuth } from '../../auth/AuthContext'
import { Button, Card, EmptyState, ErrorBanner, Input, Loading, PageHeader, Select, StatusBadge, Table, Td, Th } from '../../components/ui'
import { formatDate, formatDateTime } from '../../lib/format'
import { canWriteEnquiry } from '../../lib/role'
import { useAsync } from '../../lib/useAsync'

export function EnquiryListPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const { data, error, loading } = useAsync(() => enquiriesApi.list())
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [mine, setMine] = useState(false)

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase()
    return (data ?? []).filter((e) => {
      if (status && e.status !== status) return false
      if (mine && e.assigned_to_user_id !== user?.user_id) return false
      if (!q) return true
      return [e.enquiry_number, e.customer_name, e.company_name, e.contact_person, e.phone, e.landline_number, e.site_name, e.requirement]
        .filter(Boolean)
        .some((v) => String(v).toLowerCase().includes(q))
    })
  }, [data, search, status, mine, user?.user_id])

  return (
    <>
      <PageHeader
        title="Enquiries"
        subtitle={user?.role === 'Sales' ? 'Enquiries you created or that are assigned to you.' : 'All enquiries.'}
        actions={
          canWriteEnquiry(user?.role) && (
            <Button onClick={() => navigate('/enquiries/new')}>+ New enquiry</Button>
          )
        }
      />
      <Card bodyClassName="p-0">
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 px-4 py-3">
          <Input
            placeholder="Search number, customer, contact, phone…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="max-w-xs"
          />
          <Select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            options={ENQUIRY_STATUSES}
            placeholder="All statuses"
            className="max-w-56"
          />
          <label className="flex items-center gap-2 text-sm text-slate-600">
            <input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} className="rounded border-slate-300" />
            Assigned to me
          </label>
          <span className="ml-auto text-xs text-slate-500">{rows.length} shown</span>
        </div>
        {error && <ErrorBanner error={error} className="m-4" />}
        {loading ? (
          <div className="px-4">
            <Loading />
          </div>
        ) : rows.length === 0 ? (
          <div className="p-4">
            <EmptyState title="No enquiries match">Try clearing the filters.</EmptyState>
          </div>
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Enquiry</Th>
                <Th>Customer</Th>
                <Th>Type / category</Th>
                <Th>Status</Th>
                <Th>Owner</Th>
                <Th>Next follow-up</Th>
                <Th>Created</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {rows.map((e) => {
                const overdue = e.next_follow_up_at && new Date(e.next_follow_up_at) < new Date()
                return (
                  <tr key={e.enquiry_id} className="hover:bg-slate-50">
                    <Td>
                      <Link to={`/enquiries/${e.enquiry_id}`} className="font-medium text-indigo-600 hover:underline">
                        {e.enquiry_number}
                      </Link>
                    </Td>
                    <Td>
                      <div className="font-medium text-slate-900">{e.customer_name}</div>
                      {e.company_name && <div className="text-xs text-slate-500">{e.company_name}</div>}
                    </Td>
                    <Td>
                      <div>{e.enquiry_type}</div>
                      <div className="text-xs text-slate-500">{e.enquiry_category}</div>
                    </Td>
                    <Td>
                      <StatusBadge status={e.status} />
                    </Td>
                    <Td>{e.assigned_to_name ?? <span className="text-amber-700">Unassigned</span>}</Td>
                    <Td className={overdue ? 'font-medium text-rose-600' : ''}>{formatDateTime(e.next_follow_up_at)}</Td>
                    <Td>{formatDate(e.created_at)}</Td>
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
