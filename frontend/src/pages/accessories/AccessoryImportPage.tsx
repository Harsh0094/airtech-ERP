import { useState } from 'react'
import { Link } from 'react-router-dom'
import { accessoriesApi, downloadExport } from '../../api/accessories'
import type { AccessoryImportResult, LinkImportResult } from '../../api/types'
import { Button, Card, ErrorBanner, Notice, PageHeader, Select, Table, Td, Th } from '../../components/ui'
import { useAction } from '../../lib/useAsync'

type Mode = 'accessories' | 'compatibility'
type Result = AccessoryImportResult | LinkImportResult

const STATUS_STYLE: Record<string, string> = {
  create: 'text-emerald-700',
  update: 'text-indigo-700',
  exists: 'text-slate-500',
  error: 'font-medium text-rose-700',
}

const HELP: Record<Mode, string> = {
  accessories:
    'Columns: code, name, accessory_type, brand, unit, sale_price, rental_price, hsn_code, sac_code, inclusion_label, description, active. ' +
    'Code, name and accessory_type are required. Rows are matched by code: existing accessories are updated, new ones created. ' +
    'Blank cells keep the stored value.',
  compatibility:
    'Columns: model_code, accessory_code (the product codes). Listed links are added. Existing links are never removed here: ' +
    'remove a link on the model’s Accessories page.',
}

/** DD-015: dry run first, then save. All-or-nothing: one bad row saves nothing. */
export function AccessoryImportPage() {
  const [mode, setMode] = useState<Mode>('accessories')
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<Result | null>(null)
  const [saved, setSaved] = useState(false)
  const check = useAction()
  const save = useAction()
  const template = useAction()

  const send = (f: File, dryRun: boolean): Promise<Result> =>
    mode === 'accessories' ? accessoriesApi.import(f, dryRun) : accessoriesApi.importCompatibility(f, dryRun)

  const pick = async (f: File | null) => {
    setFile(f)
    setPreview(null)
    setSaved(false)
    if (f) setPreview((await check.run(() => send(f, true))) ?? null)
  }

  const commit = async () => {
    if (!file) return
    const result = await save.run(() => send(file, false))
    if (result) {
      setPreview(result)
      setSaved(result.saved)
    }
  }

  const summary = preview?.summary as Record<string, number> | undefined
  const changes = summary ? (summary.create ?? 0) + (summary.update ?? 0) : 0
  const canSave = !!preview && summary?.error === 0 && changes > 0 && !saved

  return (
    <>
      <PageHeader
        title="Import accessories or compatibility"
        actions={
          <Link to="/accessories">
            <Button variant="secondary">Back to accessories</Button>
          </Link>
        }
      />
      <Card title="1. Choose what to import and the file" className="mb-6">
        <div className="space-y-3 text-sm text-slate-600">
          <Select
            className="max-w-xs"
            value={mode}
            onChange={(e) => {
              setMode(e.target.value as Mode)
              setFile(null)
              setPreview(null)
              setSaved(false)
            }}
            options={[
              { value: 'accessories', label: 'Accessories' },
              { value: 'compatibility', label: 'Compatibility (model ↔ accessory)' },
            ]}
            aria-label="What to import"
          />
          <p>
            {HELP[mode]}{' '}
            <button
              type="button"
              className="text-indigo-600 hover:underline"
              onClick={() =>
                template.run(() =>
                  mode === 'accessories'
                    ? downloadExport(accessoriesApi.export, 'accessories')
                    : downloadExport(accessoriesApi.exportCompatibility, 'compatibility'),
                )
              }
            >
              Download the current list
            </button>{' '}
            to use as a template.
          </p>
          <input
            key={mode}
            type="file"
            accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            onChange={(e) => pick(e.target.files?.[0] ?? null)}
          />
        </div>
        <ErrorBanner error={check.error ?? template.error} className="mt-3" />
      </Card>

      {check.pending && <Notice>Checking the file…</Notice>}

      {preview && summary && (
        <Card
          title={saved ? '3. Saved' : '2. Preview (nothing saved yet)'}
          actions={
            !saved && (
              <Button onClick={commit} disabled={!canSave} loading={save.pending}>
                Save {changes} {mode === 'accessories' ? 'accessories' : 'links'}
              </Button>
            )
          }
          bodyClassName="p-0"
        >
          <div className="space-y-3 px-5 py-4">
            <p className="text-sm">
              <span className="text-emerald-700">{summary.create} new</span> ·{' '}
              {mode === 'accessories' ? (
                <span className="text-indigo-700">{summary.update} to update</span>
              ) : (
                <span className="text-slate-500">{summary.exists} already linked</span>
              )}{' '}
              · <span className="text-rose-700">{summary.error} with errors</span>
            </p>
            {saved ? (
              <Notice tone="success">Import saved. Every change is in the change history.</Notice>
            ) : summary.error > 0 ? (
              <Notice tone="warning">Fix the rows with errors and upload the file again. Nothing is saved until every row is valid.</Notice>
            ) : null}
            <ErrorBanner error={save.error} />
          </div>
          <Table>
            <thead>
              <tr>
                <Th>Row</Th>
                <Th>Result</Th>
                {mode === 'accessories' ? (
                  <>
                    <Th>Code</Th>
                    <Th>Name</Th>
                  </>
                ) : (
                  <>
                    <Th>Model code</Th>
                    <Th>Accessory code</Th>
                  </>
                )}
                <Th>Errors</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {preview.rows.map((r) => (
                <tr key={r.row} className={r.status === 'error' ? 'bg-rose-50' : undefined}>
                  <Td>{r.row}</Td>
                  <Td className={STATUS_STYLE[r.status]}>{r.status}</Td>
                  {'code' in r ? (
                    <>
                      <Td>{r.code}</Td>
                      <Td>{r.name}</Td>
                    </>
                  ) : (
                    <>
                      <Td>{r.model_code}</Td>
                      <Td>{r.accessory_code}</Td>
                    </>
                  )}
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
