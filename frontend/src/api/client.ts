// Shared fetch wrapper: base URL, bearer token, JSON, error parsing, 401 handling.
import { clearToken, getToken } from '../auth/session'

// Default: same origin, forwarded to the backend by the Vite proxy (vite.config.ts).
// VITE_API_BASE_URL may be a path (/api/v1) or a full URL (http://host:8000/api/v1).
export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/+$/, '')

/** An error from the backend, with its message ready to show to the user. */
export class ApiError extends Error {
  readonly status: number
  /** Individual validation messages (422) or extra lines, if any. */
  readonly details: string[]

  constructor(status: number, message: string, details: string[] = []) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.details = details
  }
}

type Query = Record<string, string | number | boolean | null | undefined>

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  body?: unknown
  query?: Query
  /** Do not treat a 401 as an expired session (used by the login call). */
  skipAuthRedirect?: boolean
  /** Return the raw Response (for file downloads). */
  raw?: boolean
}

let unauthorizedHandler: (() => void) | null = null
let activityHandler: (() => void) | null = null

/** DD-020: called by AuthProvider. Runs after each successful request (user activity). */
export function setActivityHandler(handler: (() => void) | null) {
  activityHandler = handler
}

/** Called once by AuthProvider: runs when any request gets a 401. */
export function setUnauthorizedHandler(handler: (() => void) | null) {
  unauthorizedHandler = handler
}

function buildUrl(path: string, query?: Query) {
  const url = new URL(API_BASE_URL + path, window.location.origin)
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== null && value !== '') url.searchParams.set(key, String(value))
    }
  }
  return url.toString()
}

interface ValidationIssue {
  loc?: (string | number)[]
  msg?: string
}

function cleanMessage(msg: string) {
  return msg.replace(/^Value error,\s*/i, '')
}

// Readable names for API fields that appear in validation errors (F3).
const FIELD_LABELS: Record<string, string> = {
  starts_at: 'Start time',
  ends_at: 'End time',
  next_follow_up_at: 'Next follow-up',
  follow_up_at: 'Follow-up date',
  sent_at: 'Sent time',
  delivery_date: 'Delivery date',
  delivery_address: 'Delivery address',
  payment_terms: 'Payment terms',
  delivered_at: 'Delivery date',
  document_number: 'Document number',
  document_date: 'Document date',
  lost_reason: 'Lost reason',
  lost_reason_details: 'Lost reason details',
  revision_details: 'Revision details',
  customer_name: 'Company name',
  contact_designation: 'Designation',
  phone_country_code: 'Country code',
  landline_number: 'Landline',
  enquiry_type: 'Enquiry type',
  enquiry_category: 'Category',
  rejection_category: 'Rejection category',
  affected_items: 'Affected items',
  quantity: 'Quantity',
  rate: 'Rate',
  description: 'Description',
  items: 'Items',
}

/** "items.0.quantity" -> "Item 1 quantity", "ends_at" -> "End time". */
export function fieldLabel(loc: (string | number)[]) {
  const parts = loc.filter((part) => part !== 'body' && part !== 'query')
  if (parts.length === 0) return ''
  const words = parts.map((part, index) => {
    if (typeof part === 'number') return String(part + 1)
    if (part === 'items' && typeof parts[index + 1] === 'number') return 'Item'
    const label = FIELD_LABELS[part] ?? part.replace(/_/g, ' ')
    return index === 0 ? label : label.toLowerCase()
  })
  const text = words.join(' ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** Turn FastAPI's `detail` (string, 422 array or object) into readable text. */
export function parseDetail(detail: unknown, status: number): { message: string; details: string[] } {
  if (typeof detail === 'string') return { message: detail, details: [] }

  if (Array.isArray(detail)) {
    const lines = (detail as ValidationIssue[]).map((issue) => {
      const field = fieldLabel(issue.loc ?? [])
      const msg = cleanMessage(issue.msg ?? 'Invalid value')
      return field ? `${field}: ${msg}` : msg
    })
    if (lines.length === 1) return { message: lines[0], details: [] }
    return { message: 'Please correct the following:', details: lines }
  }

  if (detail && typeof detail === 'object') {
    const obj = detail as { message?: string; conflict?: { title?: string; starts_at?: string } }
    const details: string[] = []
    if (obj.conflict?.title) {
      const when = obj.conflict.starts_at ? ` at ${new Date(obj.conflict.starts_at).toLocaleString()}` : ''
      details.push(`Conflicts with "${obj.conflict.title}"${when}`)
    }
    return { message: obj.message ?? `Request failed (${status})`, details }
  }

  return { message: `Request failed (${status})`, details: [] }
}

export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, query, skipAuthRedirect, raw } = options
  const headers: Record<string, string> = { Accept: 'application/json' }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  // FormData (file uploads) is sent as-is so the browser sets the multipart boundary.
  const isForm = body instanceof FormData
  if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json'

  let response: Response
  try {
    response = await fetch(buildUrl(path, query), {
      method,
      headers,
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, `Cannot reach the server at ${API_BASE_URL}. Check that the backend is running.`)
  }

  if (response.status === 401 && !skipAuthRedirect) {
    clearToken()
    unauthorizedHandler?.()
    throw new ApiError(401, 'Your session has expired. Please sign in again.')
  }

  if (!response.ok) {
    let detail: unknown = undefined
    try {
      detail = (await response.json()).detail
    } catch {
      // non-JSON error body
    }
    const { message, details } = parseDetail(detail, response.status)
    throw new ApiError(response.status, message, details)
  }

  activityHandler?.()
  if (raw) return response as unknown as T
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

/** Normalise any thrown value into something displayable. */
export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error
  if (error instanceof Error) return new ApiError(0, error.message)
  return new ApiError(0, 'Something went wrong')
}
