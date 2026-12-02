// Keyboard rules for data-entry forms (Phase 4c).

/** Input types where Enter activates the control itself rather than submitting implicitly. */
const BUTTON_TYPES = new Set(['submit', 'button', 'image', 'reset'])

/**
 * True when Enter in this element would submit the form implicitly and must be blocked:
 * any text-like <input>. Textareas keep multi-line Enter, buttons (Save, "+ Add item") keep
 * their click, and comboboxes handle Enter themselves before the event reaches the form.
 */
export function blocksEnterSubmit(
  target: { tagName?: string; type?: string } | null | undefined,
  key: string,
  isComposing = false,
) {
  if (key !== 'Enter' || isComposing || !target || target.tagName !== 'INPUT') return false
  return !BUTTON_TYPES.has((target.type || 'text').toLowerCase())
}
