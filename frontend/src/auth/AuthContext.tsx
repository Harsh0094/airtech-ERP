import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { authApi } from '../api/auth'
import { setActivityHandler, setUnauthorizedHandler } from '../api/client'
import type { User } from '../api/types'
import {
  EXPIRY_WARNING_MS,
  clearToken,
  getToken,
  isTokenExpired,
  returnPath,
  setToken,
  shouldRefresh,
  tokenExpiry,
} from './session'

interface AuthState {
  user: User | null
  /** True while the stored token is being checked on start-up. */
  initialising: boolean
  login: (email: string, password: string) => Promise<User>
  logout: (reason?: 'expired') => void
  /** Replace the signed-in user after a profile change (DD-014). */
  replaceUser: (user: User) => void
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const navigate = useNavigate()
  const [user, setUser] = useState<User | null>(null)
  const [initialising, setInitialising] = useState(() => {
    const stored = getToken()
    return !!stored && !isTokenExpired(stored)
  })
  const [token, setTokenState] = useState<string | null>(() => getToken())

  const logout = useCallback(
    (reason?: 'expired') => {
      clearToken()
      setTokenState(null)
      setUser(null)
      // DD-020: after an expired session, signing in returns to the same page (and its saved draft).
      const from = reason === 'expired' ? returnPath(window.location.pathname, window.location.search) : null
      navigate(reason === 'expired' ? '/login?expired=1' : '/login', { replace: true, state: from ? { from } : null })
    },
    [navigate],
  )

  // Any 401 from the API ends the session.
  useEffect(() => {
    setUnauthorizedHandler(() => logout('expired'))
    return () => setUnauthorizedHandler(null)
  }, [logout])

  // Restore the session from sessionStorage on start-up.
  useEffect(() => {
    const stored = getToken()
    if (!stored || isTokenExpired(stored)) {
      clearToken()
      return
    }
    authApi
      .me()
      .then(setUser)
      .catch(() => clearToken())
      .finally(() => setInitialising(false))
  }, [])

  // DD-020: sliding session. Activity (keys, clicks, API calls) renews the token once less
  // than 15 minutes are left, at most once a minute. An idle session still ends.
  const lastRefresh = useRef(0)
  const renew = useCallback((force = false) => {
    const current = getToken()
    if (!current) return
    const now = Date.now()
    if (!force && !shouldRefresh(tokenExpiry(current), now, lastRefresh.current)) return
    lastRefresh.current = now
    authApi
      .refresh()
      .then(({ access_token }) => {
        setToken(access_token)
        setTokenState(access_token)
      })
      .catch(() => {
        // A 401 here already ends the session through the unauthorized handler.
      })
  }, [])

  useEffect(() => {
    if (!user) return
    const onActivity = () => renew()
    setActivityHandler(onActivity)
    window.addEventListener('keydown', onActivity)
    window.addEventListener('pointerdown', onActivity)
    return () => {
      setActivityHandler(null)
      window.removeEventListener('keydown', onActivity)
      window.removeEventListener('pointerdown', onActivity)
    }
  }, [user, renew])

  // Log out when the JWT expires, with a warning 2 minutes before.
  const [warningFor, setWarningFor] = useState<string | null>(null)
  useEffect(() => {
    if (!token) return
    const exp = tokenExpiry(token)
    if (exp === null) return
    const left = exp - Date.now()
    const warn = window.setTimeout(() => setWarningFor(token), Math.max(0, left - EXPIRY_WARNING_MS))
    const end = window.setTimeout(() => logout('expired'), Math.max(0, left))
    return () => {
      window.clearTimeout(warn)
      window.clearTimeout(end)
    }
  }, [token, logout])
  const expiringSoon = !!user && !!token && warningFor === token

  const login = useCallback(async (email: string, password: string) => {
    const { access_token } = await authApi.login({ email, password })
    setToken(access_token)
    try {
      const me = await authApi.me()
      setTokenState(access_token)
      setUser(me)
      return me
    } catch (e) {
      clearToken()
      throw e
    }
  }, [])

  const value = useMemo(
    () => ({ user, initialising, login, logout, replaceUser: setUser }),
    [user, initialising, login, logout],
  )
  return (
    <AuthContext.Provider value={value}>
      {children}
      {expiringSoon && (
        <div
          role="alert"
          className="fixed inset-x-0 bottom-4 z-50 mx-auto flex w-fit max-w-[95vw] items-center gap-3 rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900 shadow-lg"
        >
          <span>Your session ends in 2 minutes. Unsaved quotation changes are kept on this device.</span>
          <button
            type="button"
            onClick={() => renew(true)}
            className="rounded-md bg-amber-600 px-3 py-1.5 font-medium text-white hover:bg-amber-700"
          >
            Stay signed in
          </button>
        </div>
      )}
    </AuthContext.Provider>
  )
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
