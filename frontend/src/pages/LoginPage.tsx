import { useState, type FormEvent } from 'react'
import { Navigate, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { Button, ErrorBanner, Field, Input, Notice } from '../components/ui'
import { useAction } from '../lib/useAsync'
import { homePath } from '../lib/role'
import { pruneDrafts } from '../lib/formDraft'

export function LoginPage() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [params] = useSearchParams()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { pending, error, run } = useAction()
  const [hasDrafts] = useState(() => pruneDrafts(window.localStorage) > 0)

  if (user) return <Navigate to={homePath(user.role)} replace />

  const from = (location.state as { from?: string } | null)?.from

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    const me = await run(() => login(email.trim(), password))
    if (me) navigate(from && from !== '/login' ? from : homePath(me.role), { replace: true })
  }

  return (
    <div className="flex min-h-full items-center justify-center px-4 py-12">
      <div className="w-full max-w-sm">
        <div className="mb-8 text-center">
          <span className="inline-flex h-11 w-11 items-center justify-center rounded-lg bg-indigo-600 text-lg font-bold text-white">A</span>
          <h1 className="mt-4 text-2xl font-semibold text-slate-900">Airtech ERP</h1>
          <p className="mt-1 text-sm text-slate-500">Sign in to the sales and order workspace</p>
        </div>
        <form onSubmit={onSubmit} className="space-y-4 rounded-lg bg-white p-6 shadow-sm ring-1 ring-slate-200">
          {params.get('expired') && !error && (
            <Notice tone="warning">
              Your session has expired. Please sign in again.
              {/* DD-020 */}
              {hasDrafts && ' Your unsaved quotation changes are kept on this device and offered when you return to the form.'}
            </Notice>
          )}
          <ErrorBanner error={error} />
          <Field label="Email" required>
            <Input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
          </Field>
          <Field label="Password" required>
            <Input
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </Field>
          <Button type="submit" loading={pending} className="w-full">
            Sign in
          </Button>
        </form>
      </div>
    </div>
  )
}
