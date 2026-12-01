import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import type { Role } from '../api/constants'
import { FullPageSpinner } from '../components/ui'
import { homePath } from '../lib/role'
import { useAuth } from './AuthContext'

export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, initialising } = useAuth()
  const location = useLocation()
  if (initialising) return <FullPageSpinner />
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  return <>{children}</>
}

export function RequireRole({ allow, children }: { allow: (role: Role | undefined) => boolean; children: ReactNode }) {
  const { user } = useAuth()
  if (!allow(user?.role)) return <Navigate to={homePath(user?.role)} replace />
  return <>{children}</>
}
