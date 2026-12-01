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

export function isTokenExpired(token: string): boolean {
  const exp = tokenExpiry(token)
  return exp !== null && exp <= Date.now()
}
