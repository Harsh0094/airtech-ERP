import assert from 'node:assert/strict'
import test from 'node:test'
import { describeChange, inclusionLabel, inclusionsPreview, moveItem, slotCandidates } from '../src/lib/accessoryMaster.ts'

const acc = (product_id: string, accessory_type: string, active = true) => ({ product_id, accessory_type, active })

test('inclusions preview matches the format line and skips empty slots', () => {
  const slots = [
    { label: 'Li-on Battery', default: { inclusion_label: null, name: 'KNB-45L' } },
    { label: 'Belt Clip', default: { inclusion_label: 'Belt Clip', name: 'KBH-18' } },
    { label: 'Antenna', default: null },
    { label: 'Case', default: { inclusion_label: 'Leather Carrying Case', name: 'KLH-131' } },
  ]
  assert.equal(inclusionsPreview(slots), 'along with Li-on Battery, Belt Clip, Leather Carrying Case')
  assert.equal(inclusionsPreview([]), '')
  assert.equal(inclusionLabel('', { inclusion_label: null, name: 'Fist mic' }), 'Fist mic')
})

test('slot candidates are active, of the slot type and compatible when the model is verified', () => {
  const pool = [acc('b1', 'Battery'), acc('b2', 'Battery'), acc('b3', 'Battery', false), acc('c1', 'Belt Clip')]
  assert.deepEqual(slotCandidates(pool, 'Battery', new Set(['b1', 'c1'])).map((a) => a.product_id), ['b1'])
  // Unverified model (no compatibility rows): every active accessory of the type.
  assert.deepEqual(slotCandidates(pool, 'Battery', new Set()).map((a) => a.product_id), ['b1', 'b2'])
})

test('moving slots up and down', () => {
  assert.deepEqual(moveItem(['a', 'b', 'c'], 2, -1), ['a', 'c', 'b'])
  assert.deepEqual(moveItem(['a', 'b', 'c'], 0, -1), ['a', 'b', 'c'])
  assert.deepEqual(moveItem(['a', 'b'], 0, 1), ['b', 'a'])
})

test('change log lines show old and new values', () => {
  assert.deepEqual(describeChange({ before_data: { sale_price: null }, after_data: { sale_price: 1200 } }), [
    'sale_price: — → 1200',
  ])
  assert.deepEqual(
    describeChange({ before_data: { accessories: ['A'] }, after_data: { accessories: ['B'], added: ['B'], removed: ['A'] } }),
    ['added B', 'removed A'],
  )
  assert.deepEqual(
    describeChange({
      before_data: { items: [{ product_id: 'p', qty_per_unit: 5, unit: 'Nos' }] },
      after_data: { items: [{ product_id: 'p', qty_per_unit: 6, unit: 'Nos' }] },
    }),
    ['items: product_id p qty_per_unit 5 unit Nos → product_id p qty_per_unit 6 unit Nos'],
  )
  assert.deepEqual(describeChange({ before_data: null, after_data: { name: 'Kit' } }), ['name: Kit'])
})
