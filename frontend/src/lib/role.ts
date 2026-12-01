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

export function homePath(role: Role | undefined) {
  return isStore(role) ? '/store/sor' : '/enquiries'
}
