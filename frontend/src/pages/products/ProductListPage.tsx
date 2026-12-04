import { useState } from 'react'
import { Link } from 'react-router-dom'
import { downloadProductsExport, productsApi } from '../../api/products'
import type { Product } from '../../api/types'
import { Button, Card, EmptyState, ErrorBanner, Input, Loading, PageHeader, Select, Table, Td, Th } from '../../components/ui'
import { formatMoney } from '../../lib/format'
import { useAction, useAsync } from '../../lib/useAsync'
import { CategoryAlongWith, CategoryDeposits } from './CategoryDeposits'

const PAGE_SIZE = 25

function PriceCell({ value, missing }: { value: number | null; missing: boolean }) {
  if (missing) {
    return (
      <span className="inline-flex rounded-md bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-700 ring-1 ring-inset ring-amber-200">
        Price missing
      </span>
    )
  }
  return <>{formatMoney(value)}</>
}

export function ProductListPage() {
  const [q, setQ] = useState('')
  const [categoryId, setCategoryId] = useState('')
  const [status, setStatus] = useState('active')
  const [priceMissing, setPriceMissing] = useState(false)
  const [page, setPage] = useState(1)

  const categories = useAsync(() => productsApi.categories(), [])
  const { data, error, loading, reload } = useAsync(
    () =>
      productsApi.list({
        q: q.trim() || undefined,
        category_id: categoryId || undefined,
        active: status === 'all' ? undefined : status === 'active',
        price_missing: priceMissing || undefined,
        // DD-015: accessories have their own screen.
        accessories: false,
        page,
        page_size: PAGE_SIZE,
      }),
    [q, categoryId, status, priceMissing, page],
  )
  const action = useAction()
  const exporting = useAction()

  const toggle = async (p: Product) => {
    if (p.active && !window.confirm(`Deactivate ${p.brand} ${p.model_number}? It will no longer be offered in quotations.`)) return
    if (await action.run(() => productsApi.setActive(p.product_id, !p.active))) await reload()
  }

  // Any filter change goes back to page 1.
  const filter = (apply: () => void) => {
    apply()
    setPage(1)
  }
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1

  return (
    <>
      <PageHeader
        title="Products"
        subtitle="Product master used for quotations. Managed by Store Manager and Admin. Accessories, compatibility and kits have their own screens."
        actions={
          <>
            <Button variant="secondary" loading={exporting.pending} onClick={() => exporting.run(downloadProductsExport)}>
              Export Excel
            </Button>
            <Link to="/products/import">
              <Button variant="secondary">Import Excel</Button>
            </Link>
            <Link to="/products/new">
              <Button>Add product</Button>
            </Link>
          </>
        }
      />
      <ErrorBanner error={categories.error ?? action.error ?? exporting.error} className="mb-4" />
      <Card bodyClassName="p-0">
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 px-5 py-3">
          <Input
            className="max-w-xs"
            placeholder="Search brand, model, name or code"
            value={q}
            onChange={(e) => filter(() => setQ(e.target.value))}
            autoFocus
          />
          <Select
            className="max-w-48"
            value={categoryId}
            onChange={(e) => filter(() => setCategoryId(e.target.value))}
            placeholder="All categories"
            options={(categories.data ?? []).map((c) => ({ value: c.category_id, label: c.name }))}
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
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input type="checkbox" checked={priceMissing} onChange={(e) => filter(() => setPriceMissing(e.target.checked))} />
            Price missing only
          </label>
          {data && <span className="ml-auto text-sm text-slate-500">{data.total} products</span>}
        </div>
        <ErrorBanner error={error} className="m-4" />
        {loading && !data ? (
          <Loading />
        ) : !data || data.items.length === 0 ? (
          <EmptyState title="No products found">Add a product or import an Excel file.</EmptyState>
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Category</Th>
                <Th>Brand</Th>
                <Th>Model</Th>
                <Th>Name</Th>
                <Th align="right">Sale price</Th>
                <Th align="right">Rental price</Th>
                <Th align="right">GST %</Th>
                <Th>Status</Th>
                <Th />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {data.items.map((p) => (
                <tr key={p.product_id} className={p.active ? 'hover:bg-slate-50' : 'bg-slate-50 text-slate-400'}>
                  <Td>{p.category}</Td>
                  <Td>{p.brand}</Td>
                  <Td className="font-medium">{p.model_number}</Td>
                  <Td>{p.name}</Td>
                  <Td align="right">
                    <PriceCell value={p.sale_price} missing={p.sale_price_missing} />
                  </Td>
                  <Td align="right">
                    <PriceCell value={p.rental_price} missing={p.rental_price_missing} />
                    {!p.rental_price_missing && <span className="text-xs text-slate-500"> /{p.rental_period_unit}</span>}
                    {/* DD-019: the daily price, when set. */}
                    {p.rental_price_daily !== null && p.rental_price_daily !== undefined && (
                      <span className="block text-xs text-slate-500">{formatMoney(p.rental_price_daily)} /day</span>
                    )}
                  </Td>
                  <Td align="right">{p.gst_rate}</Td>
                  <Td>{p.active ? 'Active' : 'Inactive'}</Td>
                  <Td align="right" className="whitespace-nowrap">
                    <Link to={`/products/${p.product_id}/edit`} className="mr-3 text-indigo-600 hover:underline">
                      Edit
                    </Link>
                    <Link to={`/products/${p.product_id}/accessories`} className="mr-3 text-indigo-600 hover:underline">
                      Accessories
                    </Link>
                    <button type="button" className="text-slate-600 hover:underline" onClick={() => toggle(p)} disabled={action.pending}>
                      {p.active ? 'Deactivate' : 'Activate'}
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
      {categories.data && <CategoryDeposits categories={categories.data} onSaved={() => void categories.reload()} />}
      {categories.data && <CategoryAlongWith categories={categories.data} onSaved={() => void categories.reload()} />}
    </>
  )
}
