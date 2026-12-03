import { useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { accessoriesApi, loadAllAccessories } from '../../api/accessories'
import { ACCESSORY_TYPES, type AccessoryType } from '../../api/constants'
import { productsApi } from '../../api/products'
import type { Compatibility, Product, StandardSet } from '../../api/types'
import { ChangeLog } from '../../components/ChangeLog'
import { Button, Card, ErrorBanner, Input, Loading, Notice, PageHeader, Select } from '../../components/ui'
import { inclusionsPreview, moveItem, slotCandidates } from '../../lib/accessoryMaster'
import { useAction, useAsync } from '../../lib/useAsync'

/** DD-015: compatible accessories and the standard set of one model. Store Manager and Admin. */
export function ModelAccessoriesPage() {
  const { id = '' } = useParams()
  const model = useAsync(() => productsApi.get(id), [id])
  const accessories = useAsync(() => loadAllAccessories(), [])
  const compatibility = useAsync(() => accessoriesApi.compatibility(id), [id])
  const standardSet = useAsync(() => accessoriesApi.standardSet(id), [id])
  const history = useAsync(() => accessoriesApi.modelHistory(id), [id])

  const error = model.error ?? accessories.error ?? compatibility.error ?? standardSet.error
  if (error) return <ErrorBanner error={error} />
  if (!model.data || !accessories.data || !compatibility.data || !standardSet.data) return <Loading />

  const refresh = async () => {
    await Promise.all([compatibility.reload(), standardSet.reload(), history.reload()])
  }

  return (
    <>
      <PageHeader
        title={`Accessories of ${model.data.brand ?? ''} ${model.data.model_number ?? ''}`}
        subtitle={`${model.data.category ?? ''} · ${model.data.name}`}
        actions={
          <Link to="/products">
            <Button variant="secondary">Back to products</Button>
          </Link>
        }
      />
      <div className="grid gap-6 xl:grid-cols-2">
        <CompatibilityPanel
          key={`c-${compatibility.data.accessories.length}-${history.data?.length ?? 0}`}
          modelId={id}
          all={accessories.data}
          saved={compatibility.data}
          onSaved={refresh}
        />
        <StandardSetPanel
          key={`s-${standardSet.data.slots.map((s) => s.slot_id).join()}`}
          modelId={id}
          model={model.data}
          all={accessories.data}
          compatibility={compatibility.data}
          saved={standardSet.data}
          onSaved={refresh}
        />
      </div>
      <ChangeLog entries={history.data} />
    </>
  )
}

function CompatibilityPanel({
  modelId,
  all,
  saved,
  onSaved,
}: {
  modelId: string
  all: Product[]
  saved: Compatibility
  onSaved: () => Promise<void>
}) {
  const [selected, setSelected] = useState(() => new Set(saved.accessories.map((a) => a.product_id)))
  const [q, setQ] = useState('')
  const [type, setType] = useState('')
  const [onlySelected, setOnlySelected] = useState(false)
  const save = useAction()

  const initial = useMemo(() => new Set(saved.accessories.map((a) => a.product_id)), [saved])
  const dirty = selected.size !== initial.size || [...selected].some((pid) => !initial.has(pid))
  const term = q.trim().toLowerCase()
  const shown = all.filter(
    (a) =>
      (!type || a.accessory_type === type) &&
      (!onlySelected || selected.has(a.product_id)) &&
      (!term || `${a.name} ${a.product_code}`.toLowerCase().includes(term)) &&
      (a.active || selected.has(a.product_id)),
  )

  const toggle = (pid: string) => {
    const next = new Set(selected)
    if (next.has(pid)) next.delete(pid)
    else next.add(pid)
    setSelected(next)
  }

  const submit = async () => {
    if (await save.run(() => accessoriesApi.setCompatibility(modelId, [...selected]))) await onSaved()
  }

  return (
    <Card
      title={`Compatible accessories (${selected.size})`}
      actions={
        <Button size="sm" onClick={submit} disabled={!dirty} loading={save.pending}>
          Save compatibility
        </Button>
      }
    >
      {!saved.verified && (
        <div className="mb-3">
          <Notice tone="warning">
            Not verified: no accessory is linked yet. Quotations offer every active accessory of a slot’s type with a
            “not verified” warning until you tick the compatible ones.
          </Notice>
        </div>
      )}
      <ErrorBanner error={save.error} className="mb-3" />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Input className="max-w-56" placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)} />
        <Select className="max-w-44" value={type} onChange={(e) => setType(e.target.value)} placeholder="All types" options={ACCESSORY_TYPES} />
        <label className="flex items-center gap-2 text-sm text-slate-700">
          <input type="checkbox" checked={onlySelected} onChange={(e) => setOnlySelected(e.target.checked)} />
          Ticked only
        </label>
      </div>
      <ul className="max-h-[32rem] divide-y divide-slate-100 overflow-y-auto rounded-md ring-1 ring-slate-200">
        {shown.length === 0 && <li className="px-3 py-4 text-sm text-slate-500">No accessories match.</li>}
        {shown.map((a) => (
          <li key={a.product_id}>
            <label className="flex cursor-pointer items-start gap-3 px-3 py-2 text-sm hover:bg-slate-50">
              <input type="checkbox" className="mt-0.5" checked={selected.has(a.product_id)} onChange={() => toggle(a.product_id)} />
              <span>
                <span className="font-medium">{a.name}</span>
                <span className="ml-2 text-xs text-slate-500">
                  {a.accessory_type} · {a.product_code}
                  {!a.active && ' · Inactive'}
                </span>
              </span>
            </label>
          </li>
        ))}
      </ul>
    </Card>
  )
}

interface SlotRow {
  key: string
  slot_type: AccessoryType
  label: string
  default_accessory_id: string
  qty: string
}

const HANDSET_SLOTS: [AccessoryType, string][] = [
  ['Battery', 'Li-on Battery'],
  ['Belt Clip', 'Belt Clip'],
  ['Antenna', 'Antenna'],
  ['Charger', 'Charger Adaptor'],
  ['Charger', 'Charger Tray'],
  ['Carrying Case', 'Leather Carrying Case'],
]

let rowKey = 0
const newRow = (slot_type: AccessoryType, label: string, default_accessory_id = '', qty = '1'): SlotRow => ({
  key: `r${++rowKey}`,
  slot_type,
  label,
  default_accessory_id,
  qty,
})

function StandardSetPanel({
  modelId,
  model,
  all,
  compatibility,
  saved,
  onSaved,
}: {
  modelId: string
  model: Product
  all: Product[]
  compatibility: Compatibility
  saved: StandardSet
  onSaved: () => Promise<void>
}) {
  const [rows, setRows] = useState<SlotRow[]>(() =>
    saved.slots.map((s) => newRow(s.slot_type, s.label, s.default_accessory?.product_id ?? '', String(s.qty))),
  )
  const [dirty, setDirty] = useState(false)
  const [errors, setErrors] = useState<string[]>([])
  const save = useAction()

  const compatibleIds = useMemo(() => new Set(compatibility.accessories.map((a) => a.product_id)), [compatibility])
  const byId = useMemo(() => new Map(all.map((a) => [a.product_id, a])), [all])

  const update = (next: SlotRow[]) => {
    setRows(next)
    setDirty(true)
  }
  const change = (index: number, patch: Partial<SlotRow>) =>
    update(rows.map((r, i) => (i === index ? { ...r, ...patch, ...(patch.slot_type ? { default_accessory_id: '' } : {}) } : r)))

  const preview = inclusionsPreview(
    rows.map((r) => ({ label: r.label, default: r.default_accessory_id ? (byId.get(r.default_accessory_id) ?? null) : null })),
  )

  const submit = async () => {
    const problems: string[] = []
    rows.forEach((r, i) => {
      if (!r.label.trim()) problems.push(`Slot ${i + 1}: label is required`)
      const qty = Number(r.qty)
      if (!(qty > 0)) problems.push(`Slot ${i + 1}: qty must be more than 0`)
    })
    setErrors(problems)
    if (problems.length) return
    const result = await save.run(() =>
      accessoriesApi.setStandardSet(
        modelId,
        rows.map((r) => ({
          slot_type: r.slot_type,
          label: r.label.trim(),
          default_accessory_id: r.default_accessory_id || null,
          qty: Number(r.qty),
        })),
      ),
    )
    if (result) {
      setDirty(false)
      await onSaved()
    }
  }

  return (
    <Card
      title="Standard set"
      actions={
        <Button size="sm" onClick={submit} disabled={!dirty} loading={save.pending}>
          Save standard set
        </Button>
      }
    >
      <p className="mb-3 text-sm text-slate-600">
        Filled in when Sales picks this model. The default of a slot can only be an active accessory of the slot’s type
        {compatibility.verified ? ' that is ticked as compatible' : ''}. Sales may swap, remove or add extras per quotation.
      </p>
      <ErrorBanner error={save.error} className="mb-3" />
      {errors.length > 0 && (
        <ul className="mb-3 list-disc pl-5 text-sm text-rose-700">
          {errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}
      {rows.length === 0 ? (
        <div className="mb-3 space-y-2 text-sm text-slate-500">
          <p>No standard set yet.</p>
          {model.category === 'Handset' && (
            <Button
              size="sm"
              variant="secondary"
              onClick={() => update(HANDSET_SLOTS.map(([type, label]) => newRow(type, label)))}
            >
              Start from the handset slots
            </Button>
          )}
        </div>
      ) : (
        <div className="mb-3 space-y-2">
          {rows.map((r, i) => {
            const candidates = slotCandidates(all, r.slot_type, compatibleIds)
            const current = r.default_accessory_id ? byId.get(r.default_accessory_id) : undefined
            const options = [
              ...(current && !candidates.includes(current)
                ? [{ value: current.product_id, label: `${current.name} (not allowed any more)` }]
                : []),
              ...candidates.map((a) => ({ value: a.product_id, label: `${a.name} · ${a.product_code}` })),
            ]
            return (
              <div key={r.key} className="grid grid-cols-12 items-center gap-2 rounded-md bg-slate-50 p-2">
                <span className="col-span-12 text-xs font-medium text-slate-500 sm:col-span-1">{i + 1}.</span>
                <Select
                  className="col-span-12 sm:col-span-3"
                  value={r.slot_type}
                  onChange={(e) => change(i, { slot_type: e.target.value as AccessoryType })}
                  options={ACCESSORY_TYPES}
                  aria-label={`Slot ${i + 1} type`}
                />
                {/* Phase 6c polish: wide enough for labels such as "Leather Carrying Case". */}
                <Input
                  className="col-span-12 min-w-0 sm:col-span-6"
                  value={r.label}
                  onChange={(e) => change(i, { label: e.target.value })}
                  maxLength={100}
                  placeholder="Label, e.g. Leather Carrying Case"
                  title={r.label}
                  aria-label={`Slot ${i + 1} label`}
                />
                <label className="col-span-12 flex items-center gap-1 text-xs text-slate-500 sm:col-span-2">
                  Qty
                  <span className="block w-20 shrink-0">
                    <Input
                      className="px-2 text-right tabular-nums"
                      type="number"
                      min={1}
                      step="1"
                      value={r.qty}
                      placeholder="1"
                      onChange={(e) => change(i, { qty: e.target.value })}
                      aria-label={`Slot ${i + 1} qty`}
                    />
                  </span>
                </label>
                <div className="col-span-12 flex justify-end gap-1 sm:col-span-3 sm:col-start-10 sm:row-start-2">
                  <Button size="sm" variant="ghost" onClick={() => update(moveItem(rows, i, -1))} disabled={i === 0} aria-label="Move up">
                    ↑
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => update(moveItem(rows, i, 1))}
                    disabled={i === rows.length - 1}
                    aria-label="Move down"
                  >
                    ↓
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => update(rows.filter((_, j) => j !== i))} aria-label="Remove slot">
                    ✕
                  </Button>
                </div>
                <Select
                  className="col-span-12 sm:col-span-8 sm:col-start-2 sm:row-start-2"
                  value={r.default_accessory_id}
                  onChange={(e) => change(i, { default_accessory_id: e.target.value })}
                  placeholder={candidates.length ? 'No default (Sales picks)' : `No ${r.slot_type} available`}
                  options={options}
                  aria-label={`Slot ${i + 1} default`}
                />
              </div>
            )
          })}
        </div>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Button size="sm" variant="secondary" onClick={() => update([...rows, newRow('Battery', '')])} disabled={rows.length >= 20}>
          + Add slot
        </Button>
      </div>
      <div className="mt-4 rounded-md bg-indigo-50 p-3 text-sm text-slate-800">
        <span className="block text-xs font-semibold text-indigo-700">Printed on the quotation line</span>
        {preview ? `${model.name}, ${preview}.` : <span className="text-slate-500">Nothing (no slot has a default).</span>}
      </div>
    </Card>
  )
}
