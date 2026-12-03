import type { Num } from '../api/types'

const dateFmt = new Intl.DateTimeFormat('en-IN', { day: '2-digit', month: 'short', year: 'numeric' })
const dateTimeFmt = new Intl.DateTimeFormat('en-IN', {
  day: '2-digit',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})
const moneyFmt = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 })
const qtyFmt = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 3 })

export const toNumber = (value: Num | null | undefined) =>
  value === null || value === undefined || value === '' ? 0 : Number(value)

export function formatDate(value: string | null | undefined) {
  if (!value) return '—'
  const d = new Date(value)
  return Number.isNaN(d.getTime()) ? value : dateFmt.format(d)
}

export function formatDateTime(value: string | null | undefined) {
  if (!value) return '—'
  const d = new Date(value)
  return Number.isNaN(d.getTime()) ? value : dateTimeFmt.format(d)
}

export const formatMoney = (value: Num | null | undefined) => moneyFmt.format(toNumber(value))
export const formatQty = (value: Num | null | undefined) => qtyFmt.format(toNumber(value))

/** Value for <input type="datetime-local"> in local time. */
export function toLocalInput(date: Date) {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

/** datetime-local value to a timezone-aware ISO string (the backend rejects naive datetimes). */
export function localInputToIso(value: string) {
  return new Date(value).toISOString()
}

/** Today as YYYY-MM-DD in local time. */
export function todayIso() {
  return toLocalInput(new Date()).slice(0, 10)
}

/** ISO timestamp (from the API) to a datetime-local value, or '' when empty. */
export function isoToLocalInput(value: string | null | undefined) {
  if (!value) return ''
  const d = new Date(value)
  return Number.isNaN(d.getTime()) ? '' : toLocalInput(d)
}

// Default working days Monday to Saturday (PRD §7). The backend reads the configured list.
const WORKING_DAYS = new Set([1, 2, 3, 4, 5, 6]) // Date.getDay(): 0 = Sunday

/**
 * F14: a sensible default for date pickers instead of "now": `days` working days ahead at `hour`:00
 * local time (Sundays skipped). With days = 0 it is later today if that is still ahead, else the
 * next working day.
 */
export function nextWorkingDayAt(days = 1, hour = 11, from = new Date()) {
  const d = new Date(from)
  d.setHours(hour, 0, 0, 0)
  let remaining = days
  if (remaining === 0 && (d <= from || !WORKING_DAYS.has(d.getDay()))) remaining = 1
  while (remaining > 0) {
    d.setDate(d.getDate() + 1)
    if (WORKING_DAYS.has(d.getDay())) remaining -= 1
  }
  return d
}

const longFmt = new Intl.DateTimeFormat('en-IN', {
  weekday: 'short',
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
})
const longDateFmt = new Intl.DateTimeFormat('en-IN', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' })

/** Readable preview under a picker, e.g. "Tue, 3 Dec 2026, 11:00 am" (F14). */
export function describeLocalInput(value: string) {
  if (!value) return ''
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return ''
  return value.length <= 10 ? longDateFmt.format(d) : longFmt.format(d)
}

export function daysSince(value: string) {
  return Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 86_400_000))
}

export const shortId = (id: string | null | undefined) => (id ? id.slice(0, 8) : '—')
