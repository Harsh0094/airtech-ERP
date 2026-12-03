import { useState } from 'react'
import { Link } from 'react-router-dom'
import { kitsApi } from '../../api/accessories'
import type { Kit } from '../../api/types'
import { Button, Card, EmptyState, ErrorBanner, Loading, PageHeader, Select, Table, Td, Th } from '../../components/ui'
import { formatQty } from '../../lib/format'
import { useAction, useAsync } from '../../lib/useAsync'

/** DD-015: kits (bill of materials) offered when their product or category is quoted. */
export function KitListPage() {
  const [status, setStatus] = useState('active')
  const { data, error, loading, reload } = useAsync(
    () => kitsApi.list(status === 'all' ? undefined : status === 'active'),
    [status],
  )
  const action = useAction()

  const toggle = async (k: Kit) => {
    if (k.active && !window.confirm(`Deactivate ${k.name}? Quotations will stop offering it.`)) return
    if (await action.run(() => kitsApi.setActive(k.kit_id, !k.active))) await reload()
  }

  return (
    <>
      <PageHeader
        title="Kits"
        subtitle="When Sales quotes the product or category, the form offers to add the kit's items, scaled by the quantity."
        actions={
          <Link to="/kits/new">
            <Button>Add kit</Button>
          </Link>
        }
      />
      <ErrorBanner error={action.error} className="mb-4" />
      <Card bodyClassName="p-0">
        <div className="flex items-center gap-3 border-b border-slate-200 px-5 py-3">
          <Select
            className="max-w-36"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            options={[
              { value: 'active', label: 'Active' },
              { value: 'inactive', label: 'Inactive' },
              { value: 'all', label: 'All' },
            ]}
          />
          {data && <span className="ml-auto text-sm text-slate-500">{data.length} kits</span>}
        </div>
        <ErrorBanner error={error} className="m-4" />
        {loading && !data ? (
          <Loading />
        ) : !data || data.length === 0 ? (
          <EmptyState title="No kits found" />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Name</Th>
                <Th>Applies to</Th>
                <Th>Added to part</Th>
                <Th>Items per unit</Th>
                <Th>Status</Th>
                <Th />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {data.map((k) => (
                <tr key={k.kit_id} className={k.active ? 'hover:bg-slate-50' : 'bg-slate-50 text-slate-400'}>
                  <Td className="font-medium">{k.name}</Td>
                  <Td>{k.applies_product ? `Product: ${k.applies_product}` : `Category: ${k.applies_category}`}</Td>
                  <Td>{k.target_sale_type}</Td>
                  <Td>
                    <ul className="text-xs">
                      {k.items.map((i) => (
                        <li key={i.kit_item_id} className={i.active ? undefined : 'text-rose-600'}>
                          {formatQty(i.qty_per_unit)} {i.unit} · {i.name}
                          {!i.active && ' (inactive, skipped)'}
                        </li>
                      ))}
                    </ul>
                  </Td>
                  <Td>{k.active ? 'Active' : 'Inactive'}</Td>
                  <Td align="right" className="whitespace-nowrap">
                    <Link to={`/kits/${k.kit_id}/edit`} className="mr-3 text-indigo-600 hover:underline">
                      Edit
                    </Link>
                    <button type="button" className="text-slate-600 hover:underline" onClick={() => toggle(k)} disabled={action.pending}>
                      {k.active ? 'Deactivate' : 'Activate'}
                    </button>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
    </>
  )
}
