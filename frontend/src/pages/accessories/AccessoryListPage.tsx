import { useState } from 'react'
import { Link } from 'react-router-dom'
import { accessoriesApi, downloadExport } from '../../api/accessories'
import { ACCESSORY_TYPES, type AccessoryType } from '../../api/constants'
import type { Product } from '../../api/types'
import { Button, Card, EmptyState, ErrorBanner, Input, Loading, PageHeader, Select, Table, Td, Th } from '../../components/ui'
import { formatMoney } from '../../lib/format'
import { useAction, useAsync } from '../../lib/useAsync'

const PAGE_SIZE = 50

/** DD-015: accessory master. Store Manager and Admin only. */
export function AccessoryListPage() {
  const [q, setQ] = useState('')
  const [type, setType] = useState('')
  const [status, setStatus] = useState('active')
  const [page, setPage] = useState(1)

  const { data, error, loading, reload } = useAsync(
    () =>
      accessoriesApi.list({
        q: q.trim() || undefined,
        accessory_type: (type || undefined) as AccessoryType | undefined,
        active: status === 'all' ? undefined : status === 'active',
        page,
        page_size: PAGE_SIZE,
      }),
    [q, type, status, page],
  )
  const action = useAction()
  const exporting = useAction()

  const toggle = async (a: Product) => {
    if (a.active && !window.confirm(`Deactivate ${a.name}? It can no longer be picked in new quotations. Saved quotations keep it.`))
      return
    if (await action.run(() => accessoriesApi.setActive(a.product_id, !a.active))) await reload()
  }
  const filter = (apply: () => void) => {
    apply()
    setPage(1)
  }
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1

  return (
    <>
      <PageHeader
        title="Accessories"
        subtitle="Batteries, chargers, antennas, cables, installation… Compatibility and standard sets are set per model on the Products screen."
        actions={
          <>
            <Button
              variant="secondary"
              loading={exporting.pending}
              onClick={() => exporting.run(() => downloadExport(accessoriesApi.export, 'accessories'))}
            >
              Export accessories
            </Button>
            <Button
              variant="secondary"
              onClick={() => exporting.run(() => downloadExport(accessoriesApi.exportCompatibility, 'compatibility'))}
            >
              Export compatibility
            </Button>
            <Link to="/accessories/import">
              <Button variant="secondary">Import Excel</Button>
            </Link>
            <Link to="/accessories/new">
              <Button>Add accessory</Button>
            </Link>
          </>
        }
      />
      <ErrorBanner error={action.error ?? exporting.error} className="mb-4" />
      <Card bodyClassName="p-0">
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 px-5 py-3">
          <Input
            className="max-w-xs"
            placeholder="Search name, code or label"
            value={q}
            onChange={(e) => filter(() => setQ(e.target.value))}
            autoFocus
          />
          <Select
            className="max-w-48"
            value={type}
            onChange={(e) => filter(() => setType(e.target.value))}
            placeholder="All types"
            options={ACCESSORY_TYPES}
          />
          <Select
            className="max-w-36"
            value={status}
            onChange={(e) => filter(() => setStatus(e.target.value))}
            options={[
              { value: 'active', label: 'Active' },
              { value: 'inactive', label: 'Inactive' },
              { value: 'all', label: 'All' },
            ]}
          />
          {data && <span className="ml-auto text-sm text-slate-500">{data.total} accessories</span>}
        </div>
        <ErrorBanner error={error} className="m-4" />
        {loading && !data ? (
          <Loading />
        ) : !data || data.items.length === 0 ? (
          <EmptyState title="No accessories found">Add an accessory or import an Excel file.</EmptyState>
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Type</Th>
                <Th>Code</Th>
                <Th>Name</Th>
                <Th>"Along with" label</Th>
                <Th>Unit</Th>
                <Th>HSN / SAC</Th>
                <Th align="right">Sale price</Th>
                <Th>Status</Th>
                <Th />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {data.items.map((a) => (
                <tr key={a.product_id} className={a.active ? 'hover:bg-slate-50' : 'bg-slate-50 text-slate-400'}>
                  <Td>{a.accessory_type}</Td>
                  <Td className="whitespace-nowrap font-medium">{a.product_code}</Td>
                  <Td className="max-w-md">{a.name}</Td>
                  <Td>{a.inclusion_label ?? <span className="text-slate-400">—</span>}</Td>
                  <Td>{a.unit}</Td>
                  <Td className="whitespace-nowrap">
                    {a.hsn_code ? `HSN ${a.hsn_code}` : a.sac_code ? `SAC ${a.sac_code}` : '—'}
                  </Td>
                  <Td align="right">
                    {a.sale_price_missing ? (
                      <span className="inline-flex rounded-md bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-700 ring-1 ring-inset ring-amber-200">
                        Price missing
                      </span>
                    ) : (
                      formatMoney(a.sale_price)
                    )}
                  </Td>
                  <Td>{a.active ? 'Active' : 'Inactive'}</Td>
                  <Td align="right" className="whitespace-nowrap">
                    <Link to={`/accessories/${a.product_id}/edit`} className="mr-3 text-indigo-600 hover:underline">
                      Edit
                    </Link>
                    <button type="button" className="text-slate-600 hover:underline" onClick={() => toggle(a)} disabled={action.pending}>
                      {a.active ? 'Deactivate' : 'Activate'}
                    </button>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
        {data && pages > 1 && (
          <div className="flex items-center justify-end gap-2 border-t border-slate-200 px-5 py-3 text-sm">
            <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>
              Previous
            </Button>
            <span>
              Page {page} of {pages}
            </span>
            <Button size="sm" variant="secondary" disabled={page >= pages} onClick={() => setPage(page + 1)}>
              Next
            </Button>
          </div>
        )}
      </Card>
    </>
  )
}
