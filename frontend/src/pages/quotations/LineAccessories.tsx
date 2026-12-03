import { useState } from 'react'
import type { ApiError } from '../../api/client'
import { kitsApi } from '../../api/accessories'
import type { AccessoryBrief, KitExpansion, QuoteOptions } from '../../api/types'
import { Button, ErrorBanner, Select } from '../../components/ui'
import {
  inclusionLabel,
  removeInclusion,
  slotInclusion,
  slotOptions,
  swapSlot,
  type ExtraMode,
  type LinkedKit,
} from '../../lib/accessoryForm'
import type { ItemRow } from '../../lib/quotationForm'

const accessoryOption = (a: AccessoryBrief) => ({ value: a.product_id, label: `${a.name} · ${a.product_code}` })

/** The "Accessories" panel of a radio line: one row per standard slot, included extras and "+ Add extra". */
export function LineAccessories({
  row,
  options,
  extras,
  onChange,
  onAddExtra,
}: {
  row: ItemRow
  options: QuoteOptions | null
  /** Compatible extras not yet on the line. */
  extras: AccessoryBrief[]
  onChange: (row: ItemRow) => void
  onAddExtra: (accessory: AccessoryBrief, mode: ExtraMode) => void
}) {
  const slots = [...(options?.slots ?? [])].sort((a, b) => a.position - b.position)
  const inSomeSlot = (index: number) => {
    const i = row.inclusions[index]
    return i.source !== 'extra' && slots.some((s) => s.slot_type === i.slot_type && s.label === i.label)
  }
  const others = row.inclusions.map((i, index) => ({ i, index })).filter(({ index }) => !inSomeSlot(index))
  const [extraId, setExtraId] = useState('')
  const [mode, setMode] = useState<ExtraMode>('charged')
  const extra = extras.find((a) => a.product_id === extraId) ?? null

  if (!slots.length && !row.inclusions.length && !extras.length) return null
  return (
    <details open className="rounded-md border border-indigo-100 bg-indigo-50/40 px-2 py-1.5 text-sm">
      <summary className="cursor-pointer select-none text-xs font-medium text-indigo-800">
        Accessories{row.inclusions.length ? ` (${row.inclusions.length} included)` : ''}
      </summary>
      <div className="mt-2 space-y-1.5">
        {options && !options.verified && (slots.length > 0 || extras.length > 0) && (
          <p className="text-xs font-medium text-amber-700">
            Compatibility not verified for this model: every active accessory of each type is offered. Check the choice.
          </p>
        )}
        {slots.map((slot) => {
          const current = slotInclusion(row, slot)
          const choices = slotOptions(slot).map(accessoryOption)
          if (current?.product_id && !choices.some((c) => c.value === current.product_id))
            choices.unshift({ value: current.product_id, label: `${current.name ?? current.product_code} (saved, not offered now)` })
          return (
            <div key={slot.slot_id} className="grid grid-cols-12 items-center gap-2">
              <span className="col-span-3 text-xs text-slate-600">
                {slot.label}
                {current?.source === 'swapped' && <span className="ml-1 text-amber-700">(swapped)</span>}
              </span>
              <Select
                className="col-span-8 py-1 text-sm"
                value={current?.product_id ?? ''}
                onChange={(ev) => {
                  const picked = slot.options.find((a) => a.product_id === ev.target.value) ?? null
                  if (ev.target.value && !picked) return
                  onChange(swapSlot(row, slots, slot, picked))
                }}
                options={choices}
                placeholder="— not included —"
                aria-label={`${slot.label} accessory`}
              />
              <button
                type="button"
                className="col-span-1 rounded px-1 text-slate-400 hover:bg-slate-100 hover:text-rose-600 disabled:opacity-30"
                aria-label={`Remove ${slot.label}`}
                disabled={!current}
                onClick={() => onChange(swapSlot(row, slots, slot, null))}
              >
                ✕
              </button>
            </div>
          )
        })}
        {others.map(({ i, index }) => (
          <div key={`${i.product_id}-${index}`} className="grid grid-cols-12 items-center gap-2">
            <span className="col-span-3 text-xs text-slate-600">{i.source === 'extra' ? 'Included extra' : i.label}</span>
            <span className="col-span-8 text-sm text-slate-800">
              {inclusionLabel(i)}
              {i.product_code && <span className="ml-1 text-xs text-slate-500">{i.product_code}</span>}
              {i.source === 'extra' && <span className="ml-1 text-xs text-amber-700">(included extra)</span>}
            </span>
            <button
              type="button"
              className="col-span-1 rounded px-1 text-slate-400 hover:bg-slate-100 hover:text-rose-600"
              aria-label={`Remove ${inclusionLabel(i)}`}
              onClick={() => onChange(removeInclusion(row, index))}
            >
              ✕
            </button>
          </div>
        ))}
        {extras.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 border-t border-indigo-100 pt-2">
            <Select
              className="w-72 py-1 text-sm"
              value={extraId}
              onChange={(ev) => setExtraId(ev.target.value)}
              options={extras.map(accessoryOption)}
              placeholder="+ Add extra…"
              aria-label="Extra accessory"
            />
            <label className="flex items-center gap-1 text-xs text-slate-700">
              <input type="radio" checked={mode === 'charged'} onChange={() => setMode('charged')} />
              Charged separately
            </label>
            <label className="flex items-center gap-1 text-xs text-slate-700">
              <input type="radio" checked={mode === 'included'} onChange={() => setMode('included')} />
              Included
            </label>
            <Button
              size="sm"
              variant="secondary"
              disabled={!extra}
              onClick={() => {
                if (!extra) return
                onAddExtra(extra, mode)
                setExtraId('')
              }}
            >
              Add
            </Button>
            <span className="text-xs text-slate-500">
              {mode === 'charged' ? 'Adds a priced line under this one.' : 'Joins the “along with …” text, marked changed.'}
            </span>
          </div>
        )}
      </div>
    </details>
  )
}

/**
 * Kit prompts of a main line: "Add <kit> (x<qty>)?" for kits not added yet, and
 * "Update <kit> quantities to x<n>?" when the line's quantity no longer matches.
 */
export function KitPrompts({
  row,
  options,
  offer,
  linked,
  onApply,
  onRescale,
}: {
  row: ItemRow
  options: QuoteOptions | null
  /** True once a product was picked or the quantity changed in this session. */
  offer: boolean
  linked: LinkedKit[]
  onApply: (expansion: KitExpansion) => void
  onRescale: (kit: LinkedKit, units: number) => void
}) {
  const [dismissed, setDismissed] = useState<Set<string>>(() => new Set())
  const [busy, setBusy] = useState('')
  const [error, setError] = useState<ApiError | null>(null)
  const [skipped, setSkipped] = useState<string[]>([])
  const units = Number(row.quantity)
  if (!(units > 0)) return null
  const dismiss = (key: string) => setDismissed((d) => new Set(d).add(key))

  const toAdd = offer
    ? (options?.kits ?? []).filter((k) => !linked.some((l) => l.kitId === k.kit_id) && !dismissed.has(`add:${k.kit_id}`))
    : []
  const toRescale = linked.filter((l) => l.units !== units && !dismissed.has(`rescale:${l.kitId}:${units}`))
  if (!toAdd.length && !toRescale.length && !error && !skipped.length) return null

  async function add(kitId: string) {
    setBusy(kitId)
    setError(null)
    try {
      const expansion = await kitsApi.expand(kitId, units, row.linkKey || undefined)
      setSkipped(expansion.skipped)
      onApply(expansion)
    } catch (err) {
      setError(err as ApiError)
    } finally {
      setBusy('')
    }
  }

  return (
    <div className="space-y-1.5">
      <ErrorBanner error={error} />
      {skipped.length > 0 && (
        <p className="text-xs font-medium text-amber-700">
          Left out because inactive: {skipped.join(', ')}.{' '}
          <button type="button" className="underline" onClick={() => setSkipped([])}>
            OK
          </button>
        </p>
      )}
      {toAdd.map((k) => (
        <div key={k.kit_id} className="flex flex-wrap items-center gap-2 rounded-md bg-sky-50 px-2 py-1.5 text-sm text-sky-900 ring-1 ring-inset ring-sky-200">
          <span>
            Add <strong>{k.name}</strong> (x{units})?
            <span className="ml-1 text-xs text-sky-700">Its lines go into the {k.target_sale_type} part.</span>
          </span>
          <Button size="sm" onClick={() => void add(k.kit_id)} loading={busy === k.kit_id}>
            Yes
          </Button>
          <Button size="sm" variant="secondary" onClick={() => dismiss(`add:${k.kit_id}`)}>
            No
          </Button>
        </div>
      ))}
      {toRescale.map((l) => (
        <div key={l.kitId} className="flex flex-wrap items-center gap-2 rounded-md bg-sky-50 px-2 py-1.5 text-sm text-sky-900 ring-1 ring-inset ring-sky-200">
          <span>
            Update <strong>{l.kitName}</strong> quantities to x{units}?
            <span className="ml-1 text-xs text-sky-700">Only quantities change; rates stay as they are.</span>
          </span>
          <Button size="sm" onClick={() => onRescale(l, units)}>
            Yes
          </Button>
          <Button size="sm" variant="secondary" onClick={() => dismiss(`rescale:${l.kitId}:${units}`)}>
            No
          </Button>
        </div>
      ))}
    </div>
  )
}
