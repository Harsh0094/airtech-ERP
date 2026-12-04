// Token storage. sessionStorage keeps the token out of other tabs and drops it
// when the tab closes; the user profile is never persisted, only re-fetched.
const TOKEN_KEY = 'airtech.accessToken'

export function getToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY)
}

export function setToken(token: string) {
  sessionStorage.setItem(TOKEN_KEY, token)
}

export function clearToken() {
  sessionStorage.removeItem(TOKEN_KEY)
}

/** Expiry time (ms since epoch) from the JWT `exp` claim, or null if unreadable. */
export function tokenExpiry(token: string): number | null {
  try {
    const part = token.split('.')[1]
    const json = atob(part.replace(/-/g, '+').replace(/_/g, '/'))
    const exp = (JSON.parse(json) as { exp?: number }).exp
    return typeof exp === 'number' ? exp * 1000 : null
  } catch {
    return null
  }
}

// DD-020: sliding session. While the user is active and less than this is left, the
// token is renewed (POST /auth/refresh) at most once a minute. An idle session warns
// 2 minutes before it ends.
export const REFRESH_BELOW_MS = 15 * 60 * 1000
export const REFRESH_MIN_GAP_MS = 60 * 1000
export const EXPIRY_WARNING_MS = 2 * 60 * 1000

/** True when an active user's token should be renewed now. */
export function shouldRefresh(expiresAt: number | null, now: number, lastAttempt: number) {
  if (expiresAt === null) return false
  const left = expiresAt - now
  return left > 0 && left < REFRESH_BELOW_MS && now - lastAttempt >= REFRESH_MIN_GAP_MS
}

/** Where an expired session sends the user back to after signing in (never the login page). */
export function returnPath(pathname: string, search: string) {
  return pathname.startsWith('/login') ? null : pathname + search
}

export function isTokenExpired(token: string): boolean {
  const exp = tokenExpiry(token)
  return exp !== null && exp <= Date.now()
}
