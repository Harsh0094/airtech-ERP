import type { Role } from '../api/constants'

const has = (allowed: readonly Role[]) => (role: Role | undefined) => !!role && allowed.includes(role)

// These mirror the role tuples in backend/app/api/v1/endpoints/*.py.
export const isStore = has(['Store Team', 'Order / Store'])
// Store roles see only enquiries/quotations linked to an SOR (DD-005); Accounts is read-only.
export const canReadEnquiries = has(['Admin', 'Sales', 'Sales Manager', 'SDE', 'Order / Store', 'Store Team', 'Accounts'])
export const canWriteEnquiry = has(['Admin', 'Sales', 'Sales Manager', 'SDE'])
export const canAssign = has(['Admin', 'Sales Manager', 'SDE'])
export const canWriteActivity = has(['Admin', 'Sales', 'Sales Manager'])
export const canWriteQuotation = has(['Admin', 'Sales', 'Sales Manager', 'SDE'])
export const canApproveQuotation = has(['Admin', 'Sales Manager'])
export const canCreateOrders = has(['Admin', 'Sales', 'Sales Manager'])
export const canReviewSor = has(['Admin', 'Order / Store', 'Store Team'])
// Product master: Store Manager and Admin only (DD-010, endpoints/products.py MANAGERS).
export const canManageProducts = has(['Admin', 'Store Manager'])
// Quotation terms master and Payment/Billing options: Admin only (DD-011, endpoints/quotation_terms.py ADMIN).
export const canManageTerms = has(['Admin'])
// Users' contact numbers (DD-014, endpoints/auth.py PATCH /auth/users/{id}): Admin only.
export const canManageUsers = has(['Admin'])

export function homePath(role: Role | undefined) {
  if (role === 'Store Manager') return '/products'
  return isStore(role) ? '/store/sor' : '/enquiries'
}
