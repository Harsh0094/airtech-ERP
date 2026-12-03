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
  type ExtraChoice,
  type ExtraMode,
  type LinkedKit,
} from '../../lib/accessoryForm'
import { addPromptKey, kitPromptsFor, rescalePromptKey, type KitPromptState } from '../../lib/kitPrompts'
import type { ItemRow } from '../../lib/quotationForm'

const accessoryOption = (a: AccessoryBrief) => ({ value: a.product_id, label: `${a.name} · ${a.product_code}` })
const box = 'h-4 w-4 shrink-0 rounded border-slate-300 text-indigo-600 disabled:opacity-40'

/**
 * The "Accessories" panel of a radio line (DD-016 rule 6): each standard slot is a checkbox
 * (ticked = included, unticking removes it and marks the line changed), a slot with
 * alternatives shows its swap list while ticked, and every compatible extra is a checkbox
 * that adds it Charged separately (the DD-015 default) or Included.
 */
export function LineAccessories({
  row,
  options,
  extras,
  onChange,
  onAddExtra,
  onRemoveExtra,
}: {
  row: ItemRow
  options: QuoteOptions | null
  /** Every compatible extra with its state on this line (accessoryForm.extraChoices). */
  extras: ExtraChoice[]
  onChange: (row: ItemRow) => void
  onAddExtra: (accessory: AccessoryBrief, mode: ExtraMode) => void
  onRemoveExtra: (accessory: AccessoryBrief) => void
}) {
  const slots = [...(options?.slots ?? [])].sort((a, b) => a.position - b.position)
  const extraIds = new Set(extras.map((c) => c.accessory.product_id))
  const inSomeSlot = (index: number) => {
    const i = row.inclusions[index]
    return i.source !== 'extra' && slots.some((s) => s.slot_type === i.slot_type && s.label === i.label)
  }
  // Inclusions shown neither as a slot nor as an extra checkbox (e.g. saved before the master changed).
  const others = row.inclusions
    .map((i, index) => ({ i, index }))
    .filter(({ i, index }) => !inSomeSlot(index) && !(i.source === 'extra' && extraIds.has(i.product_id ?? '')))
  // The mode a ticked extra will be added with; Charged separately by default (DD-015).
  const [modes, setModes] = useState<Record<string, ExtraMode>>({})

  if (!slots.length && !row.inclusions.length && !extras.length) return null
  const included = row.inclusions.length

  function setMode(c: ExtraChoice, mode: ExtraMode) {
    setModes((m) => ({ ...m, [c.accessory.product_id]: mode }))
    if (c.state && c.state !== mode) {
      onRemoveExtra(c.accessory)
      onAddExtra(c.accessory, mode)
    }
  }

  return (
    <details open className="rounded-md border border-indigo-100 bg-indigo-50/40 px-2 py-1.5 text-sm">
      <summary className="cursor-pointer select-none text-xs font-medium text-indigo-800">
        Accessories{included ? ` (${included} included)` : ''}
      </summary>
      <div className="mt-2 space-y-1.5">
        {options && !options.verified && (slots.length > 0 || extras.length > 0) && (
          <p className="text-xs font-medium text-amber-700">
            Compatibility not verified for this model: every active accessory of each type is offered. Check the choice.
          </p>
        )}
        {slots.length > 0 && <p className="text-xs font-medium text-slate-500">Standard set (untick to leave out)</p>}
        {slots.map((slot) => {
          const current = slotInclusion(row, slot)
          const offered = slotOptions(slot)
          const choices = offered.map(accessoryOption)
          if (current?.product_id && !choices.some((c) => c.value === current.product_id))
            choices.unshift({ value: current.product_id, label: `${current.name ?? current.product_code} (saved, not offered now)` })
          const fill = slot.default && offered.some((a) => a.product_id === slot.default?.product_id) ? slot.default : offered[0]
          const shown = current ? inclusionLabel(current) : (fill?.name ?? 'nothing to offer')
          return (
            <div key={slot.slot_id} className="flex flex-wrap items-center gap-2">
              <label className="flex min-w-0 flex-1 items-center gap-2">
                <input
                  type="checkbox"
                  className={box}
                  checked={!!current}
                  disabled={!current && !fill}
                  onChange={(ev) => onChange(swapSlot(row, slots, slot, ev.target.checked ? (fill ?? null) : null))}
                  aria-label={`Include ${slot.label}`}
                />
                <span className="w-36 shrink-0 text-xs text-slate-600">{slot.label}</span>
                <span className={current ? 'truncate text-slate-800' : 'truncate text-slate-400 line-through'}>{shown}</span>
                {current?.source === 'swapped' && <span className="text-xs text-amber-700">(swapped)</span>}
              </label>
              {current && choices.length > 1 && (
                <Select
                  className="w-64 py-1 text-sm"
                  value={current.product_id ?? ''}
                  onChange={(ev) => {
                    const picked = slot.options.find((a) => a.product_id === ev.target.value)
                    if (picked) onChange(swapSlot(row, slots, slot, picked))
                  }}
                  options={choices}
                  aria-label={`${slot.label} accessory`}
                />
              )}
            </div>
          )
        })}
        {others.map(({ i, index }) => (
          <label key={`${i.product_id}-${index}`} className="flex items-center gap-2">
            <input
              type="checkbox"
              className={box}
              checked
              onChange={() => onChange(removeInclusion(row, index))}
              aria-label={`Include ${inclusionLabel(i)}`}
            />
            <span className="w-36 shrink-0 text-xs text-slate-600">{i.source === 'extra' ? 'Included extra' : i.label}</span>
            <span className="text-slate-800">
              {inclusionLabel(i)}
              {i.product_code && <span className="ml-1 text-xs text-slate-500">{i.product_code}</span>}
            </span>
          </label>
        ))}
        {extras.length > 0 && (
          <div className="space-y-1 border-t border-indigo-100 pt-2">
            <p className="text-xs font-medium text-slate-500">Extras (tick to add)</p>
            {extras.map((c) => {
              const id = c.accessory.product_id
              const mode = c.state ?? modes[id] ?? 'charged'
              return (
                <div key={id} className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <label className="flex min-w-0 flex-1 items-center gap-2">
                    <input
                      type="checkbox"
                      className={box}
                      checked={!!c.state}
                      onChange={(ev) => (ev.target.checked ? onAddExtra(c.accessory, mode) : onRemoveExtra(c.accessory))}
                      aria-label={`Add extra ${c.accessory.name}`}
                    />
                    <span className="truncate text-slate-800">{c.accessory.name}</span>
                    <span className="text-xs text-slate-500">{c.accessory.product_code}</span>
                    {!c.accessory.active && <span className="text-xs text-amber-700">(inactive)</span>}
                  </label>
                  <span className="flex items-center gap-3 text-xs text-slate-700" role="radiogroup" aria-label={`${c.accessory.name} pricing`}>
                    <label className="flex items-center gap-1">
                      <input type="radio" name={`extra-${row.rowId}-${id}`} checked={mode === 'charged'} onChange={() => setMode(c, 'charged')} />
                      Charged separately
                    </label>
                    <label className="flex items-center gap-1">
                      <input type="radio" name={`extra-${row.rowId}-${id}`} checked={mode === 'included'} onChange={() => setMode(c, 'included')} />
                      Included
                    </label>
                  </span>
                </div>
              )
            })}
            <p className="text-xs text-slate-500">
              Charged separately adds a priced line under this one. Included joins the “along with …” text and marks the line changed.
            </p>
          </div>
        )}
      </div>
    </details>
  )
}

/**
 * Kit prompts of a main line: "Add <kit> (x<qty>)?" for kits not added yet, and
 * "Update <kit> quantities to x<n>?" when the line's quantity no longer matches.
 * 6d: which prompts show (offered / dismissed) is form state keyed by the line's link key,
 * so it never moves to another line when rows shift.
 */
export function KitPrompts({
  row,
  options,
  prompts,
  linked,
  onApply,
  onRescale,
  onDismiss,
}: {
  row: ItemRow
  options: QuoteOptions | null
  prompts: KitPromptState
  linked: LinkedKit[]
  onApply: (expansion: KitExpansion) => void
  onRescale: (kit: LinkedKit, units: number) => void
  onDismiss: (key: string) => void
}) {
  const [busy, setBusy] = useState('')
  const [error, setError] = useState<ApiError | null>(null)
  const [skipped, setSkipped] = useState<string[]>([])
  const { units, toAdd: addIds, toRescale } = kitPromptsFor(prompts, row.linkKey, row.quantity, options?.kits, linked)
  const toAdd = (options?.kits ?? []).filter((k) => addIds.includes(k.kit_id))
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
          <Button size="sm" variant="secondary" onClick={() => onDismiss(addPromptKey(row.linkKey, k.kit_id))}>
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
          <Button size="sm" variant="secondary" onClick={() => onDismiss(rescalePromptKey(row.linkKey, l.kitId, units))}>
            No
          </Button>
        </div>
      ))}
    </div>
  )
}
