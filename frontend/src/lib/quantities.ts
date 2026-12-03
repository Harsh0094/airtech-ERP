import type { Sor } from '../api/types'
import { toNumber } from './format'

export interface ItemProgress {
  item_id: string
  description: string
  unit: string
  ordered: number
  delivered: number
  remaining: number
}

const round3 = (n: number) => Math.round(n * 1000) / 1000

/** Ordered / delivered / remaining per SOR item. The backend does not return these. */
export function sorProgress(sor: Sor): ItemProgress[] {
  const delivered: Record<string, number> = {}
  for (const d of sor.payload.deliveries ?? []) {
    for (const [itemId, qty] of Object.entries(d.quantities)) {
      delivered[itemId] = (delivered[itemId] ?? 0) + toNumber(qty)
    }
  }
  return sor.payload.items.map((item) => {
    const ordered = toNumber(item.quantity)
    const done = round3(delivered[item.item_id] ?? 0)
    return {
      item_id: item.item_id,
      description: item.description,
      unit: item.unit,
      ordered,
      delivered: done,
      remaining: Math.max(0, round3(ordered - done)),
    }
  })
}
