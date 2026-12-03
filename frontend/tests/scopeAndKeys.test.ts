// Phase 4c: Enter never submits the quotation form from an input; DD-013 scope helpers.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { blocksEnterSubmit } from '../src/lib/formKeys.ts'
import {
  damageClauseIndex,
  emptyItem,
  scopeFromClauses,
  scopeKey,
  scopePayload,
  scopePreviewItems,
  valuesFromQuotation,
} from '../src/lib/quotationForm.ts'

// ---- Enter ------------------------------------------------------------------------

test('Enter in text-like inputs is blocked (Qty, Rate, Duration, Description, Subject…)', () => {
  for (const type of ['text', 'number', 'email', 'search', 'date', 'tel', '', undefined]) {
    assert.equal(blocksEnterSubmit({ tagName: 'INPUT', type }, 'Enter'), true, `type=${type}`)
  }
})

test('Enter in a combobox input is blocked too (the combobox handles Enter first)', () => {
  assert.equal(blocksEnterSubmit({ tagName: 'INPUT', type: 'text' }, 'Enter'), true)
})

test('textareas keep multi-line Enter and buttons keep their click', () => {
  assert.equal(blocksEnterSubmit({ tagName: 'TEXTAREA' }, 'Enter'), false)
  assert.equal(blocksEnterSubmit({ tagName: 'BUTTON', type: 'submit' }, 'Enter'), false)
  assert.equal(blocksEnterSubmit({ tagName: 'BUTTON', type: 'button' }, 'Enter'), false)
  assert.equal(blocksEnterSubmit({ tagName: 'INPUT', type: 'submit' }, 'Enter'), false)
  assert.equal(blocksEnterSubmit({ tagName: 'SELECT' }, 'Enter'), false)
})

test('other keys and IME composition are left alone', () => {
  assert.equal(blocksEnterSubmit({ tagName: 'INPUT', type: 'text' }, 'Tab'), false)
  assert.equal(blocksEnterSubmit({ tagName: 'INPUT', type: 'text' }, 'a'), false)
  assert.equal(blocksEnterSubmit({ tagName: 'INPUT', type: 'text' }, 'Enter', true), false)
  assert.equal(blocksEnterSubmit(null, 'Enter'), false)
})

// ---- Scope of Work ----------------------------------------------------------------

const DAMAGE =
  'During the Term of this contract/work order, the User shall be responsible for damage equipment (due to mishandling / burnt / water seepage / misplace / theft) in whole or part. In case equipment or its part is damage, then the charges mentioned below table shall be paid (as applicable) by the User to the Owner:'
const rows = [{ sr: 1, description: 'PTT Switch for Walkie-talkie', rate: '350', equipment: 'walkie_talkie' }]
const clauses = [
  { text: 'Clause one' },
  { text: DAMAGE, damage_table: rows, table_note: 'Exclusive of GST.' },
  { text: 'Jurisdiction: Navi Mumbai' },
]

test('clauses round-trip through the form with the table on its clause', () => {
  const form = scopeFromClauses(clauses)
  assert.equal(form.scope, `Clause one\n${DAMAGE}\nJurisdiction: Navi Mumbai`)
  assert.deepEqual(scopePayload(form.scope, form.scopeTable), clauses)
})

test('editing the damage clause keeps the table on the "below table" clause', () => {
  const form = scopeFromClauses(clauses)
  const edited = form.scope.replace('shall be paid', 'must be paid').replace('Clause one\n', '')
  const payload = scopePayload(edited, form.scopeTable)
  assert.equal(damageClauseIndex(edited, form.scopeTable), 0)
  assert.deepEqual(payload[0].damage_table, rows)
  assert.equal(payload[1].damage_table, undefined)
})

test('the table is dropped when no clause mentions it', () => {
  const form = scopeFromClauses(clauses)
  assert.equal(damageClauseIndex('Only clause', form.scopeTable), -1)
  assert.deepEqual(scopePayload('Only clause', form.scopeTable), [{ text: 'Only clause' }])
})

test('an empty table still marks its clause', () => {
  const form = scopeFromClauses([{ text: DAMAGE, damage_table: [] }])
  assert.deepEqual(form.scopeTable?.rows, [])
  assert.deepEqual(scopePayload(form.scope, form.scopeTable), [{ text: DAMAGE, damage_table: [] }])
})

test('scope preview items and the refresh key follow the equipment and the deposit', () => {
  const items = [
    { ...emptyItem(), description: 'Kenwood NX', product_id: 'p1' },
    { ...emptyItem() },
  ]
  assert.deepEqual(scopePreviewItems(items), [{ description: 'Kenwood NX', product_id: 'p1', product_code: null }])
  const base = { category: 'Rental' as const, items, deposit: '0' }
  assert.equal(scopeKey(base), scopeKey({ ...base, items: [...items, emptyItem()] }))
  assert.equal(scopeKey(base), scopeKey({ ...base, items: items.map((i) => ({ ...i, quantity: '9' })) }))
  assert.notEqual(scopeKey(base), scopeKey({ ...base, deposit: '500' }))
  assert.equal(scopeKey({ ...base, deposit: '500' }), scopeKey({ ...base, deposit: '900' }))
  assert.notEqual(scopeKey(base), scopeKey({ ...base, items: [{ ...emptyItem(), description: 'Amplifier' }] }))
})

test('a saved quotation opens with its scope snapshot, marked edited', () => {
  const v = valuesFromQuotation({
    category: 'Rental',
    subject: 's',
    items: [],
    terms: [],
    scope_clauses: clauses,
    scope_subtitle: 'RENTAL EQUIPMENT',
  } as never)
  // DD-014: a quotation read without parts opens as one part built from its header.
  assert.equal(v.parts.length, 1)
  assert.equal(v.parts[0].scopeEdited, true)
  assert.equal(v.parts[0].scopeSubtitle, 'RENTAL EQUIPMENT')
  assert.deepEqual(v.parts[0].scopeTable?.rows, rows)
})
