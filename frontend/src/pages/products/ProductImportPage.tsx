import { useState } from 'react'
import { Link } from 'react-router-dom'
import { downloadProductsExport, productsApi } from '../../api/products'
import type { ProductImportResult } from '../../api/types'
import { Button, Card, ErrorBanner, Notice, PageHeader, Table, Td, Th } from '../../components/ui'
import { useAction } from '../../lib/useAsync'

const STATUS_STYLE = {
  create: 'text-emerald-700',
  update: 'text-indigo-700',
  error: 'font-medium text-rose-700',
}

export function ProductImportPage() {
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<ProductImportResult | null>(null)
  const [saved, setSaved] = useState(false)
  const check = useAction()
  const save = useAction()
  const template = useAction()

  // Every pick runs a dry run first: nothing is saved until the user confirms.
  const pick = async (f: File | null) => {
    setFile(f)
    setPreview(null)
    setSaved(false)
    if (f) setPreview((await check.run(() => productsApi.import(f, true))) ?? null)
  }

  const commit = async () => {
    if (!file) return
    const result = await save.run(() => productsApi.import(file, false))
    if (result) {
      setPreview(result)
      setSaved(result.saved)
    }
  }

  const canSave = !!preview && preview.summary.error === 0 && preview.rows.length > 0 && !saved

  return (
    <>
      <PageHeader
        title="Import products from Excel"
        subtitle="Rows are matched by brand + model number: existing products are updated, new ones are created."
        actions={
          <Link to="/products">
            <Button variant="secondary">Back to products</Button>
          </Link>
        }
      />
      <Card title="1. Choose file" className="mb-6">
        <div className="space-y-3 text-sm text-slate-600">
          <p>
            Columns: <code>category, brand, model_number, name, description, unit, sale_price, rental_price,
            rental_period_unit, gst_rate, active, hsn_code, sac_code</code>. Category, brand, model_number and name are required. Prices may be
            left blank. On an update, blank cells keep the stored value.{' '}
            <button type="button" className="text-indigo-600 hover:underline" onClick={() => template.run(downloadProductsExport)}>
              Download the current list
            </button>{' '}
            to use as a template.
          </p>
          <input
            type="file"
            accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            onChange={(e) => pick(e.target.files?.[0] ?? null)}
          />
        </div>
        <ErrorBanner error={check.error ?? template.error} className="mt-3" />
      </Card>

      {check.pending && <Notice>Checking the file…</Notice>}

      {preview && (
        <Card
          title={saved ? '3. Saved' : '2. Preview (nothing saved yet)'}
          actions={
            !saved && (
              <Button onClick={commit} disabled={!canSave} loading={save.pending}>
                Save {preview.summary.create + preview.summary.update} products
              </Button>
            )
          }
          bodyClassName="p-0"
        >
          <div className="space-y-3 px-5 py-4">
            <p className="text-sm">
              <span className="text-emerald-700">{preview.summary.create} new</span> ·{' '}
              <span className="text-indigo-700">{preview.summary.update} to update</span> ·{' '}
              <span className="text-rose-700">{preview.summary.error} with errors</span>
            </p>
            {saved ? (
              <Notice tone="success">Import saved. Every change is recorded in the product history.</Notice>
            ) : preview.summary.error > 0 ? (
              <Notice tone="warning">Fix the rows with errors and upload the file again. Nothing is saved until every row is valid.</Notice>
            ) : null}
            <ErrorBanner error={save.error} />
          </div>
          <Table>
            <thead>
              <tr>
                <Th>Row</Th>
                <Th>Result</Th>
                <Th>Brand</Th>
                <Th>Model</Th>
                <Th>Name</Th>
                <Th>Errors</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {preview.rows.map((r) => (
                <tr key={r.row} className={r.status === 'error' ? 'bg-rose-50' : undefined}>
                  <Td>{r.row}</Td>
                  <Td className={STATUS_STYLE[r.status]}>{r.status}</Td>
                  <Td>{r.brand}</Td>
                  <Td>{r.model_number}</Td>
                  <Td>{r.name}</Td>
                  <Td className="text-rose-700">{r.errors.join('; ')}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card>
      )}
    </>
  )
}
