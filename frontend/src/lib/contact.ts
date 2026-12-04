// Contact number rules of an enquiry (DD-016 rule 2). Mirrors backend
// app/modules/enquiries/contact.py; the backend remains the authority.

export const DEFAULT_COUNTRY_CODE = '+91'

/** Common codes offered in the selector. "Other" lets the user type any +code. */
export const COUNTRY_CODES = ['+91', '+971', '+966', '+974', '+968', '+965', '+973', '+65', '+44', '+1'] as const

export const NEED_ONE_PHONE = 'Enter a mobile or landline number'

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export function countryCodeError(code: string) {
  return /^\+\d{1,4}$/.test(code.trim()) ? undefined : 'Country code must look like +91'
}

/** Digits only, without spaces, dashes or brackets. */
export const mobileDigits = (value: string) => value.replace(/[\s\-()]/g, '')

export function mobileError(value: string, code: string) {
  // DD-017 (BUG-03): blank or only separators ("-", "( )") counts as empty, never "digits only".
  const digits = mobileDigits(value.trim())
  if (!digits) return undefined
  if (!/^\d+$/.test(digits)) return 'Mobile number may contain digits only'
  if (code.trim() === '+91') return digits.length === 10 ? undefined : 'Indian mobile number must have exactly 10 digits'
  return digits.length >= 4 && digits.length <= 14 ? undefined : 'Mobile number must have 4 to 14 digits'
}

export function landlineError(value: string) {
  const raw = value.trim()
  if (!raw) return undefined
  const digits = (raw.match(/\d/g) ?? []).length
  return /^[\d\s\-()+]+$/.test(raw) && digits >= 6 && digits <= 15
    ? undefined
    : 'Landline number must have 6 to 15 digits (spaces, - ( ) + allowed)'
}

export function emailError(value: string) {
  const raw = value.trim()
  if (!raw) return 'Email is required'
  return EMAIL_RE.test(raw) ? undefined : 'Enter a valid email address'
}

export interface ContactValues {
  phone_country_code: string
  phone: string
  landline_number: string
  email: string
}

/** Field errors for the contact block, keyed like the form fields. */
export function contactErrors(v: ContactValues): Partial<Record<keyof ContactValues, string>> {
  const errors: Partial<Record<keyof ContactValues, string>> = {
    phone_country_code: countryCodeError(v.phone_country_code),
    phone: mobileError(v.phone, v.phone_country_code),
    landline_number: landlineError(v.landline_number),
    email: emailError(v.email),
  }
  if (!mobileDigits(v.phone.trim()) && !v.landline_number.trim()) errors.phone = NEED_ONE_PHONE
  return errors
}

/** "+91 9820000000" for new rows. Older rows (no code) show the stored text. */
export function displayMobile(phone: string | null | undefined, code: string | null | undefined) {
  if (!phone) return ''
  return code ? `${code} ${phone}` : phone
}
