import { useEffect, useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import type { Role } from '../api/constants'
import { enquiriesApi } from '../api/enquiries'
import { useAuth } from '../auth/AuthContext'
import { isUnassigned } from '../lib/enquiry'
import { onEnquiriesChanged } from '../lib/events'
import { canApproveQuotation, canAssign, canManageProducts, canManageTerms, canManageUsers, canReadEnquiries, canReviewSor, isStore } from '../lib/role'

interface NavItem {
  to: string
  label: string
  icon: string
  show: (role: Role | undefined) => boolean
  badge?: 'unassigned'
}

const NAV: { section: string; items: NavItem[] }[] = [
  {
    section: 'Sales',
    items: [
      { to: '/enquiries', label: 'Enquiries', icon: '📋', show: (r) => canReadEnquiries(r) && !isStore(r) },
      { to: '/assignments', label: 'Unassigned queue', icon: '📥', show: canAssign, badge: 'unassigned' },
      { to: '/approvals', label: 'Quotation approvals', icon: '✅', show: canApproveQuotation },
      { to: '/orders', label: 'Won & orders', icon: '🏆', show: (r) => canReadEnquiries(r) && !isStore(r) },
    ],
  },
  {
    section: 'Store',
    items: [
      { to: '/store/sor', label: 'SOR review', icon: '🗂️', show: canReviewSor },
      { to: '/store/deliveries', label: 'Deliveries', icon: '🚚', show: canReviewSor },
    ],
  },
  {
    section: 'Master data',
    items: [
      { to: '/products', label: 'Products', icon: '📦', show: canManageProducts },
      { to: '/accessories', label: 'Accessories', icon: '🔋', show: canManageProducts },
      { to: '/kits', label: 'Kits', icon: '🧰', show: canManageProducts },
      { to: '/admin/terms', label: 'T&C master', icon: '📜', show: canManageTerms },
      { to: '/admin/term-options', label: 'Payment & Billing', icon: '💳', show: canManageTerms },
      { to: '/admin/subjects', label: 'Quotation subjects', icon: '✉️', show: canManageTerms },
      { to: '/admin/users', label: 'Users', icon: '👥', show: canManageUsers },
    ],
  },
]

function useUnassignedCount(enabled: boolean) {
  const [count, setCount] = useState<number | null>(null)
  useEffect(() => {
    if (!enabled) return
    let alive = true
    const load = () =>
      enquiriesApi
        .list()
        .then((list) => alive && setCount(list.filter(isUnassigned).length))
        .catch(() => undefined)
    void load()
    const off = onEnquiriesChanged(load)
    return () => {
      alive = false
      off()
    }
  }, [enabled])
  return count
}

export function Layout() {
  const { user, logout } = useAuth()
  const role = user?.role
  const unassigned = useUnassignedCount(canAssign(role))

  return (
    <div className="flex h-full">
      <aside className="fixed inset-y-0 left-0 flex w-60 flex-col bg-slate-900 text-slate-300">
        <div className="flex h-14 items-center gap-2 border-b border-slate-800 px-5">
          <span className="flex h-7 w-7 items-center justify-center rounded bg-indigo-500 text-sm font-bold text-white">A</span>
          <span className="text-sm font-semibold tracking-wide text-white">Airtech ERP</span>
        </div>
        <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-5">
          {NAV.map(({ section, items }) => {
            const visible = items.filter((i) => i.show(role))
            if (visible.length === 0) return null
            return (
              <div key={section}>
                <p className="px-2 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">{section}</p>
                <ul className="space-y-0.5">
                  {visible.map((item) => (
                    <li key={item.to}>
                      <NavLink
                        to={item.to}
                        className={({ isActive }) =>
                          `flex items-center gap-2.5 rounded-md px-2 py-1.5 text-sm transition-colors ${
                            isActive ? 'bg-slate-800 font-medium text-white' : 'hover:bg-slate-800/60 hover:text-white'
                          }`
                        }
                      >
                        <span aria-hidden className="w-5 text-center">
                          {item.icon}
                        </span>
                        <span className="flex-1">{item.label}</span>
                        {item.badge === 'unassigned' && !!unassigned && (
                          <span className="rounded-full bg-amber-500 px-1.5 text-xs font-semibold text-slate-900">{unassigned}</span>
                        )}
                      </NavLink>
                    </li>
                  ))}
                </ul>
              </div>
            )
          })}
        </nav>
        <div className="border-t border-slate-800 px-4 py-3">
          <NavLink to="/profile" className="block truncate text-sm font-medium text-white hover:underline" title="My profile">
            {user?.name}
          </NavLink>
          <p className="truncate text-xs text-slate-400">
            {user?.role} · {user?.email}
          </p>
          <button
            type="button"
            onClick={() => logout()}
            className="mt-2 w-full rounded-md bg-slate-800 px-2 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
          >
            Sign out
          </button>
        </div>
      </aside>
      <main className="ml-60 min-h-full flex-1">
        <div className="mx-auto max-w-7xl px-8 py-6">
          <Outlet />
        </div>
      </main>
    </div>
  )
}
