// Small checks run in forms before submitting (F3). The backend still validates everything;
// these only catch the common mistakes early, next to the field.

export type Errors<K extends string = string> = Partial<Record<K, string>>

export const hasErrors = (errors: Errors) => Object.values(errors).some(Boolean)

export function required(value: string | null | undefined, message = 'Required') {
  return value && value.trim() ? undefined : message
}

/** datetime-local or date strings: is `end` after `start`? */
export function endAfterStart(start: string, end: string) {
  if (!start || !end) return undefined
  return new Date(end) > new Date(start) ? undefined : 'End time must be after the start time'
}

export function notInPast(value: string, message = 'Choose a time in the future') {
  if (!value) return undefined
  return new Date(value).getTime() < Date.now() - 60_000 ? message : undefined
}

/** For YYYY-MM-DD values compared with today's local date. */
export function dateNotBefore(value: string, minimum: string, message: string) {
  if (!value) return undefined
  return value < minimum ? message : undefined
}

export function dateNotAfter(value: string, maximum: string, message: string) {
  if (!value) return undefined
  return value > maximum ? message : undefined
}

export function positiveNumber(value: string | number, message = 'Must be more than 0') {
  const n = Number(value)
  return Number.isFinite(n) && n > 0 ? undefined : message
}

export function nonNegativeNumber(value: string | number, message = 'Cannot be negative') {
  if (value === '' || value === null || value === undefined) return 'Required'
  const n = Number(value)
  return Number.isFinite(n) && n >= 0 ? undefined : message
}
