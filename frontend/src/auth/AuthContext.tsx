import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { authApi } from '../api/auth'
import { setUnauthorizedHandler } from '../api/client'
import type { User } from '../api/types'
import { clearToken, getToken, isTokenExpired, setToken, tokenExpiry } from './session'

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
      navigate(reason === 'expired' ? '/login?expired=1' : '/login', { replace: true })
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

  // Log out automatically when the JWT expires (the backend has no refresh).
  useEffect(() => {
    if (!token) return
    const exp = tokenExpiry(token)
    if (exp === null) return
    const timer = window.setTimeout(() => logout('expired'), Math.max(0, exp - Date.now()))
    return () => window.clearTimeout(timer)
  }, [token, logout])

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
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
