import type { LinkedKit } from './accessoryForm.ts'

// 6d: which kit prompts a main line shows. The state belongs to the quotation form and is
// keyed by the line's link key, never by its row position: kits and extras insert rows,
// a kit can add Part A and re-letter the parts, and a dismissal must stay with its line.

export interface KitPromptState {
  /** Link keys of main lines whose product was picked or quantity changed in this session. */
  offered: string[]
  /** Dismissed prompts: `add:<linkKey>:<kitId>` and `rescale:<linkKey>:<kitId>:<units>`. */
  dismissed: string[]
}

export const emptyKitPrompts = (): KitPromptState => ({ offered: [], dismissed: [] })

export const addPromptKey = (linkKey: string, kitId: string) => `add:${linkKey}:${kitId}`
export const rescalePromptKey = (linkKey: string, kitId: string, units: number) => `rescale:${linkKey}:${kitId}:${units}`

/** Start offering kits for this line (after a product pick or quantity change). */
export function offerKits(state: KitPromptState, linkKey: string): KitPromptState {
  if (!linkKey || state.offered.includes(linkKey)) return state
  return { ...state, offered: [...state.offered, linkKey] }
}

/** "No" on one prompt of one line. */
export function dismissPrompt(state: KitPromptState, key: string): KitPromptState {
  return state.dismissed.includes(key) ? state : { ...state, dismissed: [...state.dismissed, key] }
}

/**
 * The prompts of the main line with this link key and quantity: kits it may add (only once
 * offered) and kits already linked to it whose quantities no longer match.
 */
export function kitPromptsFor(
  state: KitPromptState,
  linkKey: string,
  quantity: string,
  kits: { kit_id: string }[] | null | undefined,
  linked: LinkedKit[],
) {
  const units = Number(quantity)
  if (!linkKey || !(units > 0)) return { units, toAdd: [] as string[], toRescale: [] as LinkedKit[] }
  const mine = linked.filter((l) => l.linkKey === linkKey)
  const toAdd = state.offered.includes(linkKey)
    ? (kits ?? [])
        .map((k) => k.kit_id)
        .filter((id) => !mine.some((l) => l.kitId === id) && !state.dismissed.includes(addPromptKey(linkKey, id)))
    : []
  const toRescale = mine.filter(
    (l) => l.units !== units && !state.dismissed.includes(rescalePromptKey(linkKey, l.kitId, units)),
  )
  return { units, toAdd, toRescale }
}
