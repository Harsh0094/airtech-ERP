import { useEffect, useState } from 'react'
import { authApi } from '../api/auth'
import { useAuth } from '../auth/AuthContext'
import { canAssign } from './role'

/**
 * Resolve user ids to names for timelines. The backend now returns the name next to
 * each id (F2); pass it as `known` and it wins. The user list is only a fallback for
 * older rows, and only roles that can assign (Admin, Sales Manager, SDE) can load it.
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

  return (id: string | null | undefined, known?: string | null) => {
    if (!id) return known ?? '—'
    if (user && id === user.user_id) return `${user.name} (you)`
    return known || names[id] || 'Unknown user'
  }
}
