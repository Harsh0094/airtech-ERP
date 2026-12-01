import { useEffect, useState } from 'react'
import { authApi } from '../api/auth'
import { useAuth } from '../auth/AuthContext'
import { shortId } from './format'
import { canAssign } from './role'

/**
 * Resolve user ids to names for timelines. The user list is only available to
 * roles that can assign (Admin, Sales Manager, SDE); others see their own name
 * and a short id for everyone else.
 */
export function useUserNames() {
  const { user } = useAuth()
  const [names, setNames] = useState<Record<string, string>>({})

  useEffect(() => {
    if (!canAssign(user?.role)) return
    let alive = true
    authApi
      .users()
      .then((list) => alive && setNames(Object.fromEntries(list.map((u) => [u.user_id, u.name]))))
      .catch(() => undefined)
    return () => {
      alive = false
    }
  }, [user?.role])

  return (id: string | null | undefined, fallback?: string | null) => {
    if (!id) return fallback ?? '—'
    if (user && id === user.user_id) return `${user.name} (you)`
    return names[id] ?? fallback ?? `User ${shortId(id)}`
  }
}
