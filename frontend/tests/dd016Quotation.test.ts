// DD-016 rules 4, 5 and 7 in the quotation form. Run with `npm test`.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { QUOTATION_CATEGORIES, TERM_APPLICABILITY } from '../src/api/constants.ts'
import {
  MAX_PARTS,
  SALE_TYPES,
  defaultPayment,
  defaultShowTax,
  effectiveDeposit,
  emptyItem,
  isOutright,
  orderedSubjects,
  partLetter,
  productRate,
  saleTypeLabel,
  usesDuration,
  validityError,
} from '../src/lib/quotationForm.ts'

const t = (subject_text: string, sale_type: string | null, display_order: number) => ({ subject_text, sale_type, display_order })

test('subject templates for the first part sale type come first, then admin order', () => {
  const templates = [
    t('Rental WT', 'Rental', 10),
    t('Rental WT, BS & Amps', 'Rental', 20),
    t('Outright WT', 'Outright Sale', 30),
    t('AMC WT', 'CAMC', 40),
    t('Any', null, 5),
  ]
  assert.deepEqual(orderedSubjects(templates, 'Outright Sale').map((x) => x.subject_text),
    ['Outright WT', 'Any', 'Rental WT', 'Rental WT, BS & Amps', 'AMC WT'])
  assert.deepEqual(orderedSubjects(templates, undefined).map((x) => x.subject_text),
    ['Any', 'Rental WT', 'Rental WT, BS & Amps', 'Outright WT', 'AMC WT'])
})

test('validity must be 1 to 120 whole days', () => {
  for (const ok of ['1', '30', '120']) assert.equal(validityError(ok), undefined)
  for (const bad of ['0', '121', '365', '', '1.5', 'x']) assert.equal(validityError(bad), 'Validity must be 1 to 120 days')
})

test('CAMC and NAMC are shown under AMC, other sale types as stored', () => {
  assert.equal(saleTypeLabel('CAMC'), 'AMC – CAMC')
  assert.equal(saleTypeLabel('NAMC'), 'AMC – NAMC')
  assert.equal(saleTypeLabel('Rental'), 'Rental')
})

test('part types: Rental, Outright, Airtime, AMC (CAMC/NAMC), Accessories (Outright)', () => {
  assert.deepEqual(SALE_TYPES.map(saleTypeLabel),
    ['Rental', 'Outright Sale', 'Airtime/Frequency', 'AMC – CAMC', 'AMC – NAMC', 'Accessories (Outright)'])
  assert.deepEqual([...SALE_TYPES].sort(), [...QUOTATION_CATEGORIES].sort())
  assert.ok(TERM_APPLICABILITY.some((t) => t.category === 'Accessories (Outright)' && t.field === 'applicable_accessories'))
})

test('Accessories (Outright) behaves as an outright sale', () => {
  const acc = 'Accessories (Outright)' as const
  assert.equal(isOutright(acc), true)
  assert.equal(isOutright('Rental'), false)
  assert.equal(defaultPayment(acc), 'Advance')
  assert.equal(usesDuration(acc), false)
  assert.equal(defaultShowTax(acc, true), false)
  assert.equal(defaultShowTax(acc, false), true)
  const price = { sale_price: 395, rental_price: 50, sale_price_missing: false, rental_price_missing: false, rental_period_unit: null }
  assert.equal(productRate(price, acc), 395)
  assert.equal(effectiveDeposit({ category: acc, deposit: '5000', depositOverridden: true, items: [emptyItem()] }), 0)
})

test('up to 26 parts, lettered A to Z', () => {
  assert.equal(MAX_PARTS, 26)
  assert.equal(partLetter(0), 'A')
  assert.equal(partLetter(8), 'I')
  assert.equal(partLetter(25), 'Z')
})
