// Phase 6d: security deposit, Outright default Payment and validity days in the form. Run with `npm test`.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { KitExpansion, Product } from '../src/api/types.ts'
import { applyKit } from '../src/lib/accessoryForm.ts'
import {
  applyProduct,
  applyValidity,
  computedDeposit,
  depositPending,
  effectiveDeposit,
  emptyItem,
  emptyPart,
  partsPayload,
  valuesFromQuotation,
  type ItemRow,
  type PartValues,
} from '../src/lib/quotationForm.ts'

const line = (description: string, quantity: string, depositPerUnit: string): ItemRow => ({
  ...emptyItem(),
  description,
  product_id: `P-${description}`,
  quantity,
  rate: '900',
  duration: '12',
  depositPerUnit,
})

const orion = (): PartValues => ({
  ...emptyPart('Rental'),
  items: [line('Walkie-talkie', '50', '5000'), line('Base Station', '1', '8000'), line('Amplifier', '2', '10000')],
})

test('6d: Orion deposit is 50 x 5,000 + 1 x 8,000 + 2 x 10,000 = 2,78,000 and follows the quantities', () => {
  const part = orion()
  assert.equal(computedDeposit(part.items), 278000)
  assert.equal(effectiveDeposit(part), 278000)
  const more = { ...part, items: part.items.map((r, i) => (i === 0 ? { ...r, quantity: '60' } : r)) }
  assert.equal(effectiveDeposit(more), 328000)
})

test('6d: a typed deposit overrides the computed one; Outright Sale has none', () => {
  const part = { ...orion(), deposit: '200000', depositOverridden: true }
  assert.equal(effectiveDeposit(part), 200000)
  assert.equal(effectiveDeposit({ ...part, depositOverridden: false }), 278000)
  assert.equal(effectiveDeposit({ ...part, category: 'Outright Sale' }), 0)
  // Other sale types keep the typed value as before.
  assert.equal(effectiveDeposit({ ...part, category: 'CAMC', depositOverridden: false, deposit: '500' }), 500)
})

test('6d: the payload sends the deposit with its override flag (Rental only)', () => {
  const [auto] = partsPayload([orion()], 'create')
  assert.equal(auto.security_deposit, 278000)
  assert.equal(auto.deposit_overridden, false)
  const [typed] = partsPayload([{ ...orion(), deposit: '1000', depositOverridden: true }], 'create')
  assert.equal(typed.security_deposit, 1000)
  assert.equal(typed.deposit_overridden, true)
  const [outright] = partsPayload([{ ...emptyPart('Outright Sale'), deposit: '5000' }], 'create')
  assert.equal(outright.security_deposit, 0)
  assert.equal(outright.deposit_overridden, null)
})

test('6d: a picked product brings its deposit per unit; a saved line keeps its snapshot', () => {
  const product = {
    product_id: 'P1', category_id: 'C1', category: 'Amplifier', product_code: 'AMP-1', brand: 'Generic',
    model_number: 'AMP-1', name: 'Amplifier BDA', description: null, unit: 'Nos', sale_price: null,
    rental_price: 3000, rental_period_unit: 'month', gst_rate: 18, active: true, sale_price_missing: true,
    rental_price_missing: false, created_at: null, updated_at: null, deposit_per_unit: null,
    category_deposit_per_unit: 10000, deposit_amount: 10000,
  } as Product
  assert.equal(applyProduct(emptyItem(), product, 'Rental').depositPerUnit, '10000')

  const values = valuesFromQuotation({
    quotation_id: 'q', subject: 'S', category: 'Rental', items: [], terms: [], scope_clauses: [],
    parts: [{
      part_id: 'p', position: 1, letter: 'A', category: 'Rental', title: null, show_tax: true, note: null, groups: [],
      terms: [], scope_clauses: [], security_deposit: 250000, deposit_overridden: true, deposit_computed: 278000,
      items: [
        { item_id: 'i', quotation_id: 'q', description: 'Amplifier', product_id: 'P1', quantity: 2, unit: 'Nos', rate: 3000,
          duration: 12, line_total: 0, position: 1, deposit_per_unit: 10000 },
        { item_id: 'j', quotation_id: 'q', description: 'Old line', product_id: 'P2', quantity: 1, unit: 'Nos', rate: 1,
          duration: 1, line_total: 0, position: 2, deposit_per_unit: null },
      ],
    }],
  } as never)
  const [part] = values.parts
  assert.equal(part.items[0].depositPerUnit, '10000')
  assert.equal(part.depositOverridden, true)
  assert.equal(part.deposit, '250000')
  // A line saved before 6d has no snapshot: the server fills it in on save.
  assert.equal(depositPending({ ...part, depositOverridden: false }), true)
  assert.equal(depositPending(orion()), false)
})

test('6d: an Outright Sale part pays in Advance by default, also when a kit creates it', () => {
  assert.equal(emptyPart('Outright Sale').paymentTerms, 'Advance')
  assert.equal(emptyPart('Rental').paymentTerms, '')
  const kit: KitExpansion = {
    kit_id: 'K', kit_name: 'Kit', target_sale_type: 'Outright Sale', part_title: 'Accessories', units: 1,
    lines: [], skipped: [],
  }
  const [created] = applyKit([orion()], kit, 'L1')
  assert.equal(created.category, 'Outright Sale')
  assert.equal(created.paymentTerms, 'Advance')
})

test('6d: validity clauses follow the validity days (backend engine.apply_validity)', () => {
  const terms = [
    'Validity: This offer is valid for 60days from the date of this offer.',
    'Payment: Within 60 days from the date of submission of bill.',
    'Validity of Offer: This offer is valid for 30days, from the date of this offer.',
  ].join('\n')
  assert.equal(
    applyValidity(terms, '45'),
    [
      'Validity: This offer is valid for 45 days from the date of this offer.',
      'Payment: Within 60 days from the date of submission of bill.',
      'Validity of Offer: This offer is valid for 45 days, from the date of this offer.',
    ].join('\n'),
  )
  assert.equal(applyValidity(terms, ''), terms)
})
