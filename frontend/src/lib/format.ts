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

export function daysSince(value: string) {
  return Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 86_400_000))
}

export const shortId = (id: string | null | undefined) => (id ? id.slice(0, 8) : '—')
