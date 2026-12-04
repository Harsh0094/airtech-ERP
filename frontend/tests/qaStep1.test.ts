// QA round 1, step 1 (DD-017): "Ready to send" label, line category rebuilt on reopen.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { QuotationItem } from '../src/api/types.ts'
import { quotationStatusLabel } from '../src/lib/quotation.ts'
import { partFromSaved } from '../src/lib/quotationForm.ts'

test('BUG-01: an approved or approval-free quotation shows "Ready to send"', () => {
  assert.equal(quotationStatusLabel({ status: 'Pending Approval', approval_status: 'Approved' }), 'Ready to send')
  assert.equal(quotationStatusLabel({ status: 'Pending Approval', approval_status: 'Not Required' }), 'Ready to send')
  assert.equal(quotationStatusLabel({ status: 'Pending Approval', approval_status: 'Pending' }), 'Pending Approval')
  assert.equal(quotationStatusLabel({ status: 'Sent', approval_status: 'Approved' }), 'Sent')
})

const saved = (over: Partial<QuotationItem>) =>
  ({ item_id: 'i', quotation_id: 'q', description: 'Radio', quantity: 1, unit: 'Nos', rate: 10, duration: 1,
     line_total: 10, position: 1, ...over }) as QuotationItem

test('BUG-04: a saved product line keeps its category when the quotation is reopened', () => {
  const part = partFromSaved({
    category: 'Rental',
    terms: [],
    scope_clauses: [],
    items: [
      saved({ position: 1, product_id: 'p1', category_id: 'c1', category_name: 'Walkie-talkie' }),
      saved({ position: 2, product_id: null, category_id: null }),
    ],
  })
  assert.equal(part.items[0].category_id, 'c1')
  assert.equal(part.items[0].product_id, 'p1')
  assert.equal(part.items[1].category_id, '')
})
