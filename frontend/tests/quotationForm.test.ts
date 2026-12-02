// Run with `npm test` (node --test; Node 24 strips the TypeScript types itself).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { applyProduct, emptyItem, productDescription } from '../src/lib/quotationForm.ts'

const p = (brand: string, model_number: string, name: string) => ({ brand, model_number, name })

test('name that already names brand and model is used alone', () => {
  assert.equal(productDescription(p('Motorola', 'R7 FKP IS', 'Motorola R7 FKP IS 350MHz')), 'Motorola R7 FKP IS 350MHz')
})

test('brand and model are never repeated when punctuation differs', () => {
  // The click-test case: "Motorola R7 FKP IS 350MHz — Motorola R7 FKP IS (350MHz)".
  const d = productDescription(p('Motorola', 'R7 FKP IS 350MHz', 'Motorola R7 FKP IS (350MHz)'))
  assert.equal(d, 'Motorola R7 FKP IS (350MHz)')
  assert.equal(d.match(/Motorola/g)?.length, 1)
})

test('name contained in brand + model gives the label alone', () => {
  assert.equal(productDescription(p('Kenwood', 'NX-1300', 'Kenwood NX 1300')), 'Kenwood NX 1300')
  assert.equal(productDescription(p('Kenwood', 'K90T', 'K90T')), 'K90T')
})

test('a generic name is prefixed with brand and model', () => {
  assert.equal(productDescription(p('Kenwood', 'K90T', 'Walkie-talkie')), 'Kenwood K90T — Walkie-talkie')
})

test('Outright Sale fixes the duration at 1', () => {
  const product = {
    category_id: 'c', product_id: 'p', product_code: 'X', brand: 'B', model_number: 'M', name: 'Radio', unit: 'Nos',
    sale_price: 100, rental_price: 10, sale_price_missing: false, rental_price_missing: false, rental_period_unit: 'month',
  }
  const row = { ...emptyItem(), duration: '12' }
  assert.equal(applyProduct(row, product as never, 'Outright Sale').duration, '1')
  assert.equal(applyProduct(row, product as never, 'Rental').duration, '12')
})
