// QA round 1, step 3 (DD-019): Days/Months per Rental line, deposit from 30 days, totals order.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Product, QuotationItem } from '../src/api/types.ts'
import {
  applyProduct,
  computedDeposit,
  emptyItem,
  emptyPart,
  itemsPayload,
  lineDays,
  partFromSaved,
  partsPayload,
  priceMissing,
  productRate,
  setRowUnit,
} from '../src/lib/quotationForm.ts'
import { computePartTotals, totalsRows } from '../src/lib/totals.ts'

const product = (over: Partial<Product> = {}) =>
  ({
    product_id: 'p1', category_id: 'c1', product_code: 'KEN-NX', brand: 'Kenwood', model_number: 'NX-3220', name: 'Radio',
    unit: 'Nos', sale_price: 20000, rental_price: 1200, rental_period_unit: 'month', sale_price_missing: false,
    rental_price_missing: false, rental_price_daily: 80, rental_price_daily_missing: false, deposit_amount: 5000,
    ...over,
  }) as unknown as Product

test('REQ-01: the daily rate comes from the daily price and is never calculated', () => {
  const p = product()
  assert.equal(productRate(p, 'Rental', 'day'), 80)
  assert.equal(productRate(p, 'Rental', 'month'), 1200)
  const blank = product({ rental_price_daily: null, rental_price_daily_missing: true })
  assert.equal(productRate(blank, 'Rental', 'day'), null)
  assert.equal(priceMissing(blank, 'Rental', 'day'), true)
  assert.equal(priceMissing(blank, 'Rental', 'month'), false)
})

test('REQ-01: switching a line to Days re-prices it unless the rate was typed', () => {
  const row = applyProduct(emptyItem(), product(), 'Rental')
  assert.equal(row.rate, '1200')
  assert.equal(row.rate_unit, 'per month')
  const days = setRowUnit(row, 'day', 'Rental')
  assert.equal(days.rate, '80')
  assert.equal(days.rate_unit, 'per day')
  assert.equal(days.duration_unit, 'day')
  const typed = setRowUnit({ ...row, rate: '999', rateOverridden: true }, 'day', 'Rental')
  assert.equal(typed.rate, '999')
  const missing = setRowUnit(applyProduct(emptyItem(), product({ rental_price_daily: null, rental_price_daily_missing: true }), 'Rental'), 'day', 'Rental')
  assert.equal(missing.rate, '')
})

test('REQ-02: deposit only for lines of 30 days or more (1 month = 30 days)', () => {
  const line = (duration: string, duration_unit: 'day' | 'month') => ({ quantity: '2', depositPerUnit: '5000', duration, duration_unit })
  assert.equal(lineDays({ duration: '1', duration_unit: 'month' }), 30)
  assert.equal(computedDeposit([line('3', 'day')]), 0)
  assert.equal(computedDeposit([line('29', 'day')]), 0)
  assert.equal(computedDeposit([line('30', 'day')]), 10000)
  assert.equal(computedDeposit([line('1', 'month')]), 10000)
  assert.equal(computedDeposit([line('3', 'day'), line('12', 'month')]), 10000)
})

test('BUG-06: Rental totals order with a deposit; the deposit is never in the basic amount', () => {
  const t = computePartTotals({ items: [{ quantity: '10', rate: '1000', duration: '3' }], freight: '0', taxPercent: '18', securityDeposit: '50000' })
  assert.equal(t.basic, 30000)
  assert.equal(t.total, 30000 + 5400 + 50000)
  const rows = totalsRows({ category: 'Rental', ...t, taxLabel: 'GST @ 18%', showTax: true })
  assert.deepEqual(rows.map((r) => [r.label, r.value]), [
    ['Rental Charges', 30000],
    ['GST @ 18% on Rental Charges', 5400],
    ['Total Rental Charges (incl. GST)', 35400],
    ['Refundable Security Deposit (no GST)', 50000],
    ['Total Amount Payable (incl. refundable deposit)', 85400],
  ])
  const plain = totalsRows({ category: 'Rental', ...t, deposit: 0, total: 35400, taxLabel: 'GST @ 18%', showTax: true })
  assert.deepEqual(plain.map((r) => r.label), ['Subtotal', 'Total Basic Amount', 'GST @ 18%', 'Grand Total'])
})

test('unit and note round-trip through the form', () => {
  const saved = { item_id: 'i', quotation_id: 'q', description: 'Radio', quantity: 2, unit: 'Nos', rate: 80, duration: 3,
    duration_unit: 'day', note: 'Rs.70 rental + Rs.10 damages', line_total: 480, position: 1 } as unknown as QuotationItem
  const part = partFromSaved({ category: 'Rental', terms: [], scope_clauses: [], items: [saved], duration_unit: 'day' })
  assert.equal(part.durationUnit, 'day')
  assert.equal(part.items[0].duration_unit, 'day')
  assert.equal(part.items[0].note, 'Rs.70 rental + Rs.10 damages')
  const [sent] = partsPayload([part], 'edit')
  assert.equal(sent.duration_unit, 'day')
  assert.equal(sent.items[0].duration_unit, 'day')
  assert.equal(sent.items[0].note, 'Rs.70 rental + Rs.10 damages')
  // Other sale types send no unit.
  assert.equal(itemsPayload(part.items)[0].duration_unit, null)
  assert.equal(partsPayload([{ ...emptyPart('CAMC'), items: part.items }], 'edit')[0].duration_unit, null)
})
