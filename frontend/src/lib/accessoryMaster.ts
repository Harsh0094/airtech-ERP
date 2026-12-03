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

/** One slot as the standard-set audit stores it (product code of the default, or null). */
export interface AuditSlot {
  slot_type: string
  label: string
  qty: number
  default: string | null
}

const qtyText = (q: unknown) => String(Number(q ?? 1))

/**
 * Phase 6c polish: one readable line per standard-set change, from the audit's before /
 * after slot lists (the audit rows themselves are unchanged). Slots are matched by type and
 * label; a slot whose label changed is matched by type when that is unambiguous.
 */
export function formatStandardSetChange(before: readonly AuditSlot[] | null | undefined, after: readonly AuditSlot[]): string[] {
  const old = [...(before ?? [])]
  const now = [...after]
  const pairs: [AuditSlot, AuditSlot][] = []
  const key = (s: AuditSlot) => `${s.slot_type}|${s.label}`
  const unmatchedOld = old.filter((o) => !now.some((n) => key(n) === key(o)))
  const unmatchedNew = now.filter((n) => !old.some((o) => key(o) === key(n)))
  for (const n of now) {
    const o = old.find((x) => key(x) === key(n))
    if (o) pairs.push([o, n])
  }
  // A renamed slot: the only unmatched slot of its type on each side.
  for (const n of [...unmatchedNew]) {
    const sameTypeOld = unmatchedOld.filter((o) => o.slot_type === n.slot_type)
    const sameTypeNew = unmatchedNew.filter((x) => x.slot_type === n.slot_type)
    if (sameTypeOld.length === 1 && sameTypeNew.length === 1) {
      pairs.push([sameTypeOld[0], n])
      unmatchedOld.splice(unmatchedOld.indexOf(sameTypeOld[0]), 1)
      unmatchedNew.splice(unmatchedNew.indexOf(n), 1)
    }
  }

  const lines: string[] = []
  for (const n of now) {
    if (unmatchedNew.includes(n)) {
      lines.push(`Added slot ${n.label}: ${n.default ?? 'no default'} (qty ${qtyText(n.qty)})`)
      continue
    }
    const pair = pairs.find(([, x]) => x === n)
    if (!pair) continue
    const [o] = pair
    if (o.label !== n.label) lines.push(`Renamed slot ${o.label} → ${n.label}`)
    if ((o.default ?? null) !== (n.default ?? null))
      lines.push(`Changed default ${n.label}: ${o.default ?? 'none'} → ${n.default ?? 'none'}`)
    if (Number(o.qty ?? 1) !== Number(n.qty ?? 1)) lines.push(`Changed qty ${n.label}: ${qtyText(o.qty)} → ${qtyText(n.qty)}`)
  }
  for (const o of unmatchedOld) lines.push(`Removed slot ${o.label}`)

  // Order: compare the kept slots' sequence before and after.
  const keptOld = old.filter((o) => pairs.some(([x]) => x === o))
  const keptNewOrder = now.filter((n) => pairs.some(([, x]) => x === n)).map((n) => pairs.find(([, x]) => x === n)![0])
  if (keptOld.some((o, i) => keptNewOrder[i] !== o)) lines.push(`Changed slot order: ${now.map((n) => n.label).join(', ')}`)
  return lines.length ? lines : ['No change to the slots']
}

/** One line per changed field of a change-log entry: "field: old → new". */
export function describeChange(entry: { before_data: Record<string, unknown> | null; after_data: Record<string, unknown> }) {
  const after = entry.after_data ?? {}
  if (Array.isArray(after.slots)) {
    const before = entry.before_data?.slots
    return formatStandardSetChange(Array.isArray(before) ? (before as AuditSlot[]) : [], after.slots as AuditSlot[])
  }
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
