// Pure helpers of the accessory master screens (DD-015). Only type imports, so node --test
// can load this file directly.
/** The fields these helpers read, present on both AccessoryBrief and Product. */
interface Labelled {
  inclusion_label?: string | null
  name: string
}
interface Pickable {
  product_id: string
  accessory_type?: string | null
  active: boolean
}

/** Printed name of an included accessory: its own label, then the slot label, then its name. */
export function inclusionLabel(slotLabel: string, accessory: Labelled) {
  return (accessory.inclusion_label || slotLabel || accessory.name || '').trim()
}

/** Same text as the backend (expand.inclusions_text): slots without a default are skipped. */
export function inclusionsPreview(
  slots: { label: string; default: Labelled | null }[],
) {
  const labels = slots.filter((s) => s.default).map((s) => inclusionLabel(s.label, s.default!)).filter(Boolean)
  return labels.length ? `along with ${labels.join(', ')}` : ''
}

/** Move one entry up (-1) or down (+1). Out-of-range moves return the list unchanged. */
export function moveItem<T>(list: readonly T[], index: number, delta: -1 | 1): T[] {
  const target = index + delta
  if (index < 0 || index >= list.length || target < 0 || target >= list.length) return [...list]
  const next = [...list]
  ;[next[index], next[target]] = [next[target], next[index]]
  return next
}

/** Accessories that may be a slot default: active, of the slot's type and, when the model is verified, compatible. */
export function slotCandidates<T extends Pickable>(
  pool: readonly T[],
  slotType: string,
  compatibleIds: ReadonlySet<string>,
) {
  return pool.filter(
    (a) => a.active && a.accessory_type === slotType && (compatibleIds.size === 0 || compatibleIds.has(a.product_id)),
  )
}

function show(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—'
  if (Array.isArray(value)) {
    if (value.length === 0) return 'none'
    return value
      .map((v) =>
        v && typeof v === 'object'
          ? Object.entries(v as Record<string, unknown>)
              .filter(([, x]) => x !== null && x !== undefined && x !== '')
              .map(([k, x]) => `${k} ${String(x)}`)
              .join(' ')
          : String(v),
      )
      .join('; ')
  }
  return String(value)
}

/** One line per changed field of a change-log entry: "field: old → new". */
export function describeChange(entry: { before_data: Record<string, unknown> | null; after_data: Record<string, unknown> }) {
  const after = entry.after_data ?? {}
  if (Array.isArray(after.added) || Array.isArray(after.removed)) {
    const parts = []
    if ((after.added as unknown[] | undefined)?.length) parts.push(`added ${show(after.added)}`)
    if ((after.removed as unknown[] | undefined)?.length) parts.push(`removed ${show(after.removed)}`)
    return parts
  }
  const before = entry.before_data
  return Object.keys(after).map((key) =>
    before ? `${key}: ${show(before[key])} → ${show(after[key])}` : `${key}: ${show(after[key])}`,
  )
}
