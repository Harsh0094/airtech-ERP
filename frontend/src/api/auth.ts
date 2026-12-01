import { apiFetch } from './client'
import type { Role } from './constants'
import type { LoginRequest, TokenResponse, User } from './types'

export const authApi = {
  login: (body: LoginRequest) =>
    apiFetch<TokenResponse>('/auth/login', { method: 'POST', body, skipAuthRedirect: true }),
  me: () => apiFetch<User>('/auth/me'),
  /** Active users; Admin, Sales Manager and SDE only. */
  users: (role?: Role) => apiFetch<User[]>('/auth/users', { query: { role } }),
}
