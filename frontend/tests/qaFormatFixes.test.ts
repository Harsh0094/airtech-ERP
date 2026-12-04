// DD-021: "along with" text (#18) and the Rental deposit switch (auto / none).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Product } from '../src/api/types.ts'
import {
  applyProduct,
  depositModeOf,
  effectiveDeposit,
  emptyItem,
  emptyPart,
  partFromSaved,
  partsPayload,
  withAlongWith,
} from '../src/lib/quotationForm.ts'

test('#18: "along with" text follows the description once', () => {
  assert.equal(
    withAlongWith('Amplifier', 'N-male Connectors, T-Connectors, Low Loss RF Cable, 7.5 DB Antennas & power Supply etc.'),
    'Amplifier along with N-male Connectors, T-Connectors, Low Loss RF Cable, 7.5 DB Antennas & power Supply etc.',
  )
  assert.equal(withAlongWith('Base Station.', 'along with Microphone, DC Cable etc.'), 'Base Station along with Microphone, DC Cable etc.')
  assert.equal(withAlongWith('Radio', ''), 'Radio')
  assert.equal(withAlongWith('Radio', null), 'Radio')
})

test('#18: picking a product adds its "along with" text to the description', () => {
  const amp = { product_id: 'p', category_id: 'c', product_code: 'AMP', brand: '', model_number: '', name: 'Amplifier',
    unit: 'Nos', sale_price: null, rental_price: 4000, rental_period_unit: 'month', sale_price_missing: true,
    rental_price_missing: false, along_with: 'N-male Connectors etc.' } as unknown as Product
  assert.equal(applyProduct(emptyItem(), amp, 'Rental').description, 'Amplifier along with N-male Connectors etc.')
})

const rentalPart = (depositMode: '' | 'auto' | 'none') => ({
  ...emptyPart('Rental'),
  depositMode,
  items: [{ ...emptyItem(), description: 'Radio', quantity: '2', rate: '1000', duration: '3', depositPerUnit: '5000' }],
})

test('deposit switch: none charges no deposit; unset follows the Admin default', () => {
  assert.equal(effectiveDeposit(rentalPart('auto')), 10000)
  assert.equal(effectiveDeposit(rentalPart('none')), 0)
  assert.equal(effectiveDeposit(rentalPart(''), 'none'), 0)
  assert.equal(effectiveDeposit(rentalPart(''), 'auto'), 10000)
  assert.equal(depositModeOf({ depositMode: '' }, 'none'), 'none')
})

test('deposit switch: sent only when chosen; a saved part without one reads as auto', () => {
  assert.equal(partsPayload([rentalPart('none')], 'edit')[0].deposit_mode, 'none')
  assert.equal(partsPayload([rentalPart('')], 'create')[0].deposit_mode, null)
  assert.equal(partsPayload([{ ...rentalPart('none'), category: 'CAMC' }], 'edit')[0].deposit_mode, null)
  assert.equal(partFromSaved({ category: 'Rental', items: [], terms: [], scope_clauses: [], deposit_mode: null }).depositMode, 'auto')
  assert.equal(partFromSaved({ category: 'Rental', items: [], terms: [], scope_clauses: [], deposit_mode: 'none' }).depositMode, 'none')
})
