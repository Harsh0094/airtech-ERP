import type { QuotationCategory } from '../api/constants'
import type {
  AccessoryBrief,
  KitExpansion,
  KitLine,
  LineDefaults,
  QuotationInclusion,
  QuotationItem,
  QuoteOptions,
  QuoteOptionSlot,
} from '../api/types'
import { emptyItem, emptyPart, itemNumbers, orderedIndexes, partLetter, type ItemRow, type PartValues } from './quotationForm.ts'

// DD-015 (Phase 6c): the quotation form fills a radio line's "along with …" accessories from
// its standard set, offers compatible swaps and extras, and adds kits (installation items)
// as their own lines. Pure functions, so `npm test` runs them directly. The master is only
// read through quote-options and kit expansion; each line keeps its own snapshot.

let linkKeys = 0
/** A key that ties kit and extra lines to their main line across replace-all saves. */
export const newLinkKey = () => `L${Date.now().toString(36)}${(++linkKeys).toString(36)}`

// ---- "along with …" -----------------------------------------------------------------

/** Printed name of one included accessory: its short label, the slot label, its name (backend `inclusion_label`). */
export const inclusionLabel = (i: Pick<QuotationInclusion, 'inclusion_label' | 'label' | 'name'>) =>
  (i.inclusion_label || i.label || i.name || '').trim()

/** "along with Li-on Battery, Belt Clip, …", or '' when nothing is included (backend `inclusions_text`). */
export function inclusionsText(inclusions: QuotationInclusion[] | null | undefined) {
  const labels = (inclusions ?? []).map(inclusionLabel).filter(Boolean)
  return labels.length ? `along with ${labels.join(', ')}` : ''
}

/** The description as the PDF prints it, before its closing full stop (backend `parts.described`). */
export function describedText(description: string, inclusions: QuotationInclusion[] | null | undefined) {
  const text = inclusionsText(inclusions)
  const d = description.trim()
  if (!text) return d
  return d ? `${d.replace(/[\s.,]+$/, '')}, ${text}` : text[0].toUpperCase() + text.slice(1)
}

// ---- Standard set ----------------------------------------------------------------------

type SlotLike = Pick<QuoteOptionSlot, 'slot_type' | 'label' | 'qty'>

export function toInclusion(a: AccessoryBrief, slot: SlotLike | null, source: QuotationInclusion['source']): QuotationInclusion {
  return {
    slot_type: slot?.slot_type ?? a.accessory_type,
    label: slot?.label ?? (a.inclusion_label || a.name),
    inclusion_label: a.inclusion_label || slot?.label || null,
    product_id: a.product_id,
    product_code: a.product_code,
    name: a.name,
    qty: slot?.qty ?? 1,
    source,
  }
}

/** The inclusions of a standard set: one per slot that has a default, in slot order. */
export const slotDefaults = (options: Pick<QuoteOptions, 'slots'>): QuotationInclusion[] =>
  [...options.slots]
    .sort((a, b) => a.position - b.position)
    .filter((s) => s.default)
    .map((s) => toInclusion(s.default as AccessoryBrief, s, 'default'))

const numberOrNull = (value: string) => (value.trim() === '' ? null : Number(value))

/** The snapshot behind the "changed" tag. A main or extra line leaves quantity out: it is the user's choice. */
export function lineDefaults(row: ItemRow, withQuantity = false): LineDefaults {
  return {
    description: row.description.trim(),
    ...(withQuantity ? { quantity: Number(row.quantity) } : {}),
    unit: row.unit || 'Nos',
    rate: numberOrNull(row.rate),
    hsn_code: row.hsn_code.trim() || null,
    sac_code: row.sac_code.trim() || null,
    remark: row.remark.trim() || null,
    inclusions: row.inclusions,
  }
}

/**
 * After a model is picked: its standard-set inclusions and the origin snapshot. A product
 * without slots keeps no origin (it is an ordinary line), but keeps its link key for kits.
 */
export function fillFromOptions(row: ItemRow, options: Pick<QuoteOptions, 'slots'>): ItemRow {
  const linkKey = row.linkKey || newLinkKey()
  if (!options.slots.length) return { ...row, linkKey, inclusions: [], origin: null }
  const filled = { ...row, linkKey, inclusions: slotDefaults(options) }
  return { ...filled, origin: { source: 'standard', link_key: linkKey, default: lineDefaults(filled) } }
}

const inSlot = (i: QuotationInclusion, slot: Pick<QuoteOptionSlot, 'slot_type' | 'label'>) =>
  i.source !== 'extra' && i.slot_type === slot.slot_type && i.label === slot.label

/** The inclusion currently filling a slot, if any. */
export const slotInclusion = (row: Pick<ItemRow, 'inclusions'>, slot: Pick<QuoteOptionSlot, 'slot_type' | 'label'>) =>
  row.inclusions.find((i) => inSlot(i, slot)) ?? null

/** Options of a slot: only the compatible accessories of its type (all of the type for an unverified model). */
export const slotOptions = (slot: Pick<QuoteOptionSlot, 'options'>) => slot.options.filter((a) => a.active)

/**
 * Fill a slot with another option (null empties it). The slot's own default counts as
 * "default", anything else as "swapped". Inclusions stay in slot order, extras last.
 */
export function swapSlot(row: ItemRow, slots: QuoteOptionSlot[], slot: QuoteOptionSlot, accessory: AccessoryBrief | null): ItemRow {
  const rest = row.inclusions.filter((i) => !inSlot(i, slot))
  if (!accessory) return { ...row, inclusions: rest }
  const next = toInclusion(accessory, slot, accessory.product_id === slot.default?.product_id ? 'default' : 'swapped')
  const at = row.inclusions.findIndex((i) => inSlot(i, slot))
  const inclusions = at >= 0 ? row.inclusions.map((i, k) => (k === at ? next : i)) : [...rest, next]
  const ordered = [...slots].sort((a, b) => a.position - b.position)
  const rank = (i: QuotationInclusion) => {
    if (i.source === 'extra') return 1e6
    const n = ordered.findIndex((s) => inSlot(i, s))
    return n >= 0 ? n : 1e5
  }
  return { ...row, inclusions: inclusions.map((i, k) => ({ i, k })).sort((a, b) => rank(a.i) - rank(b.i) || a.k - b.k).map((x) => x.i) }
}

export const removeInclusion = (row: ItemRow, index: number): ItemRow => ({
  ...row,
  inclusions: row.inclusions.filter((_, k) => k !== index),
})

// ---- Extras -----------------------------------------------------------------------------

export type ExtraMode = 'charged' | 'included'

/** Compatible extras not yet on the line (included, or as a charged line with its link key). */
export function extrasFor(options: Pick<QuoteOptions, 'extras'>, items: ItemRow[], rowId: string) {
  const main = items.find((r) => r.rowId === rowId)
  if (!main) return []
  const used = new Set([
    ...main.inclusions.map((i) => i.product_id),
    ...items.filter((r) => r.linkKey && r.linkKey === main.linkKey && r.origin?.source === 'extra').map((r) => r.product_id),
  ])
  return options.extras.filter((a) => a.active && !used.has(a.product_id))
}

/** DD-016 rule 6: an extra offered as a checkbox, with how it is on the line now (null = not on it). */
export interface ExtraChoice {
  accessory: AccessoryBrief
  state: ExtraMode | null
}

const isChargedExtra = (r: ItemRow, linkKey: string, productId: string) =>
  !!linkKey && r.linkKey === linkKey && r.origin?.source === 'extra' && r.product_id === productId

/**
 * Every compatible extra of the line as a checkbox: the active ones, plus any already on the
 * line (so a deactivated extra saved earlier can still be unticked). Accessories filling a
 * standard slot are left out: their slot checkbox controls them.
 */
export function extraChoices(options: Pick<QuoteOptions, 'extras'>, items: ItemRow[], rowId: string): ExtraChoice[] {
  const main = items.find((r) => r.rowId === rowId)
  if (!main) return []
  // An accessory already filling a standard slot is shown there, not again as an extra.
  const inSlots = new Set(main.inclusions.filter((i) => i.source !== 'extra').map((i) => i.product_id))
  return options.extras
    .filter((accessory) => !inSlots.has(accessory.product_id))
    .map((accessory): ExtraChoice => {
      const included = main.inclusions.some((i) => i.source === 'extra' && i.product_id === accessory.product_id)
      const charged = items.some((r) => isChargedExtra(r, main.linkKey, accessory.product_id))
      return { accessory, state: included ? 'included' : charged ? 'charged' : null }
    })
    .filter((c) => c.accessory.active || c.state)
}

/** Untick an extra: drop it from the "along with" text and remove its charged line(s). */
export function removeExtra(items: ItemRow[], rowId: string, productId: string): ItemRow[] {
  const main = items.find((r) => r.rowId === rowId)
  if (!main) return items
  return items
    .filter((r) => !isChargedExtra(r, main.linkKey, productId))
    .map((r) =>
      r.rowId === rowId
        ? { ...r, inclusions: r.inclusions.filter((i) => !(i.source === 'extra' && i.product_id === productId)) }
        : r,
    )
}

const masterRate = (a: Pick<AccessoryBrief, 'sale_price' | 'rental_price'>, saleType: QuotationCategory | '') =>
  saleType === 'Rental' ? a.rental_price : a.sale_price

/**
 * Add an extra to the line with this row id (6d: never by index, rows shift). Charged
 * separately (the default) inserts a priced line directly under it, in the same group, with
 * the master rate (blank when missing) and the same link key. Included adds it to the
 * "along with" text.
 */
export function addExtra(items: ItemRow[], rowId: string, accessory: AccessoryBrief, mode: ExtraMode, saleType: QuotationCategory | ''): ItemRow[] {
  const index = items.findIndex((r) => r.rowId === rowId)
  if (index < 0) return items
  const main = items[index]
  const linkKey = main.linkKey || newLinkKey()
  if (mode === 'included') {
    const next = { ...main, linkKey, inclusions: [...main.inclusions, toInclusion(accessory, null, 'extra')] }
    return items.map((r, k) => (k === index ? next : r))
  }
  const rate = masterRate(accessory, saleType)
  const row: ItemRow = {
    ...emptyItem(main.group_no),
    description: accessory.name,
    product_id: accessory.product_id,
    product_code: accessory.product_code,
    productLabel: accessory.product_code,
    product: {
      sale_price: accessory.sale_price,
      rental_price: accessory.rental_price,
      sale_price_missing: accessory.sale_price === null,
      rental_price_missing: accessory.rental_price === null,
      rental_period_unit: null,
    },
    quantity: main.quantity,
    duration: main.duration,
    unit: accessory.unit || 'Nos',
    rate: rate === null ? '' : String(rate),
    hsn_code: accessory.hsn_code ?? '',
    sac_code: accessory.sac_code ?? '',
    linkKey,
  }
  const extra: ItemRow = { ...row, origin: { source: 'extra', link_key: linkKey, default: lineDefaults(row) } }
  let at = index + 1
  while (at < items.length && items[at].linkKey === linkKey && items[at].origin?.source === 'extra') at += 1
  const out = items.map((r, k) => (k === index ? { ...main, linkKey } : r))
  out.splice(at, 0, extra)
  return out
}

// ---- Kits ---------------------------------------------------------------------------------

const isKitLine = (r: ItemRow, linkKey: string, kitId?: string) =>
  r.origin?.source === 'kit' && r.origin.link_key === linkKey && (!kitId || r.origin.kit_id === kitId)

const isBlankRow = (r: ItemRow) => !r.description.trim() && !r.product_id

export function kitRow(line: KitLine, group_no: number, linkKey: string, expansion: Pick<KitExpansion, 'units' | 'kit_name'>): ItemRow {
  return {
    ...emptyItem(group_no),
    description: line.description,
    product_id: line.product_id,
    product_code: line.product_code ?? '',
    productLabel: line.product_code ?? '',
    quantity: String(line.quantity),
    unit: line.unit || 'Nos',
    rate: line.rate === null ? '' : String(line.rate),
    // Never re-priced by a Sale type change: the kit's own rate (or a blank) is kept.
    rateOverridden: true,
    hsn_code: line.hsn_code ?? '',
    sac_code: line.sac_code ?? '',
    remark: line.remark ?? '',
    linkKey,
    origin: { ...line.origin, link_key: linkKey, units: expansion.units, kit_name: expansion.kit_name },
  }
}

/**
 * Put an expanded kit into the quotation. The target part is the first one of the kit's
 * sale type; if there is none, it is created from the kit's part title and placed first as
 * Part A (the others move down a letter). The lines go into this kit's group for the link
 * key (replaced in place on a re-apply), or into a new group titled with the kit name.
 */
export function applyKit(parts: PartValues[], expansion: KitExpansion, linkKey: string): PartValues[] {
  let out = [...parts]
  let at = out.findIndex((p) => p.category === expansion.target_sale_type)
  if (at < 0) {
    out = [{ ...emptyPart(expansion.target_sale_type, expansion.part_title), items: [], groups: [] }, ...out]
    at = 0
  }
  const part = out[at]
  const first = part.items.findIndex((r) => isKitLine(r, linkKey, expansion.kit_id))
  let items: ItemRow[]
  let groups = part.groups
  let group_no: number
  if (first >= 0) {
    group_no = part.items[first].group_no
    items = part.items.filter((r) => !isKitLine(r, linkKey, expansion.kit_id))
    items.splice(first, 0, ...expansion.lines.map((l) => kitRow(l, group_no, linkKey, expansion)))
  } else {
    items = part.items.filter((r) => !isBlankRow(r))
    if (!items.length) groups = []
    const used = [...items.map((r) => r.group_no || 1), ...groups.map((g) => g.group_no)]
    group_no = used.length ? Math.max(...used) + 1 : 1
    items = [...items, ...expansion.lines.map((l) => kitRow(l, group_no, linkKey, expansion))]
  }
  if (!groups.some((g) => g.group_no === group_no && g.title.trim())) {
    groups = [...groups.filter((g) => g.group_no !== group_no), { group_no, title: expansion.kit_name }].sort(
      (a, b) => a.group_no - b.group_no,
    )
  }
  out[at] = { ...part, items, groups }
  return out
}

export interface LinkedKit {
  linkKey: string
  kitId: string
  kitName: string
  units: number
}

/** The kits already added for each main line (by link key), with the units they were expanded for. */
export function linkedKits(parts: Pick<PartValues, 'items'>[]): LinkedKit[] {
  const seen = new Map<string, LinkedKit>()
  for (const part of parts) {
    for (const r of part.items) {
      const o = r.origin
      if (o?.source !== 'kit' || !o.link_key || !o.kit_id) continue
      const key = `${o.link_key}:${o.kit_id}`
      if (!seen.has(key))
        seen.set(key, { linkKey: o.link_key, kitId: o.kit_id, kitName: o.kit_name ?? 'Kit', units: Number(o.units ?? 0) })
    }
  }
  return [...seen.values()]
}

const round3 = (n: number) => Math.round(n * 1000) / 1000

/**
 * "Update <kit> quantities to x<n>?": rescale only the quantities of the kit lines linked to
 * the main line, from the units they were expanded for. Rates (typed or not) are untouched.
 */
export function rescaleKit(parts: PartValues[], linkKey: string, kitId: string, units: number): PartValues[] {
  return parts.map((part) => ({
    ...part,
    items: part.items.map((r) => {
      if (!isKitLine(r, linkKey, kitId) || !r.origin) return r
      const old = Number(r.origin.units) || units
      const factor = units / old
      const d = r.origin.default
      return {
        ...r,
        quantity: String(round3(Number(r.quantity) * factor)),
        origin: {
          ...r.origin,
          units,
          default: d.quantity !== undefined ? { ...d, quantity: round3(Number(d.quantity) * factor) } : d,
        },
      }
    }),
  }))
}

// ---- "changed" tag and blank rates ---------------------------------------------------------

const CHANGE_FIELDS = ['description', 'quantity', 'unit', 'rate', 'hsn_code', 'sac_code', 'remark'] as const

const rowValue = (row: ItemRow, field: (typeof CHANGE_FIELDS)[number]): string | number | null => {
  switch (field) {
    case 'quantity':
      return numberOrNull(row.quantity)
    case 'rate':
      return numberOrNull(row.rate)
    case 'unit':
      return row.unit || 'Nos'
    default:
      return row[field].trim() || null
  }
}

const same = (field: string, a: unknown, b: unknown) => {
  const blank = (v: unknown) => v === null || v === undefined || v === ''
  if (field === 'quantity' || field === 'rate') return blank(a) || blank(b) ? blank(a) && blank(b) : Number(a) === Number(b)
  const clean = (v: unknown) => (blank(v) ? null : field === 'unit' ? String(v) : String(v).trim() || null)
  return (field === 'unit' ? clean(a) ?? 'Nos' : clean(a)) === (field === 'unit' ? clean(b) ?? 'Nos' : clean(b))
}

const inclusionKeys = (list: QuotationInclusion[] | undefined) =>
  (list ?? []).map((i) => `${i.product_id ?? i.product_code ?? i.name ?? ''}|${Number(i.qty ?? 1)}`).sort().join(',')

/** Fields that differ from the line's origin snapshot (backend `parts.line_changes`). */
export function lineChanges(row: ItemRow): string[] {
  const origin = row.origin
  if (!origin?.source) return []
  const d = origin.default ?? {}
  const changed: string[] = CHANGE_FIELDS.filter((f) => f in d && !same(f, rowValue(row, f), d[f]))
  if (
    row.inclusions.some((i) => i.source === 'swapped' || i.source === 'extra') ||
    ('inclusions' in d && inclusionKeys(row.inclusions) !== inclusionKeys(d.inclusions))
  )
    changed.push('inclusions')
  return changed
}

const label = (multi: boolean, letter: string, number: string) =>
  multi ? `Part ${letter} ${number.replace(/\.$/, '')}` : number.replace(/\.$/, '')

/** "Part A 1c", "Part B 02" (or "02" for one part) for every form line whose rate is blank. */
export function blankRateLines(parts: Pick<PartValues, 'items'>[]): string[] {
  const multi = parts.length > 1
  return parts.flatMap((p, n) => {
    const numbers = itemNumbers(p.items)
    return orderedIndexes(p.items)
      .map((i) => ({ r: p.items[i], number: numbers[i] }))
      .filter(({ r }) => r.rate.trim() === '' && !isBlankRow(r))
      .map(({ number }) => label(multi, partLetter(n), number))
  })
}

/** The same labels for a saved quotation, from its printed Sr. Nos. (detail page). */
export function savedBlankRateLines(parts: { letter: string; items: Pick<QuotationItem, 'rate' | 'sr' | 'position'>[] }[]) {
  const multi = parts.length > 1
  return parts.flatMap((p) =>
    [...p.items]
      .sort((a, b) => a.position - b.position)
      .filter((i) => i.rate === null || i.rate === undefined || i.rate === '')
      .map((i) => label(multi, p.letter, i.sr ?? String(i.position))),
  )
}
