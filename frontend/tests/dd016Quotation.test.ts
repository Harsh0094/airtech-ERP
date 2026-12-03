// DD-016 rules 4, 5 and 7 in the quotation form. Run with `npm test`.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { orderedSubjects, saleTypeLabel, validityError } from '../src/lib/quotationForm.ts'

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
