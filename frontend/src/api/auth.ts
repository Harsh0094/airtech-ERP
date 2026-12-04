import { apiFetch } from './client'
import type { Role } from './constants'
import type { LoginRequest, TokenResponse, User, UserContactUpdate } from './types'

export const authApi = {
  login: (body: LoginRequest) =>
    apiFetch<TokenResponse>('/auth/login', { method: 'POST', body, skipAuthRedirect: true }),
  me: () => apiFetch<User>('/auth/me'),
  /** DD-020: renew a valid token (sliding session). An expired token gets a 401. */
  refresh: () => apiFetch<TokenResponse>('/auth/refresh', { method: 'POST' }),
  /** Active users; Admin, Sales Manager and SDE only. */
  users: (role?: Role) => apiFetch<User[]>('/auth/users', { query: { role } }),
  /** DD-014: the signed-in user's own mobile / tel. */
  updateMe: (body: UserContactUpdate) => apiFetch<User>('/auth/me', { method: 'PATCH', body }),
  /** DD-014: Admin only. */
  updateUser: (userId: string, body: UserContactUpdate) =>
    apiFetch<User>(`/auth/users/${userId}`, { method: 'PATCH', body }),
}
