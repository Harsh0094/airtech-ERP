// DD-015 (Phase 6c): quotation form automation. Run with `npm test`.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { AccessoryBrief, KitExpansion, QuoteOptions, QuoteOptionSlot } from '../src/api/types.ts'
import {
  addExtra,
  applyKit,
  blankRateLines,
  describedText,
  extrasFor,
  fillFromOptions,
  inclusionsText,
  lineChanges,
  linkedKits,
  rescaleKit,
  savedBlankRateLines,
  slotInclusion,
  slotOptions,
  swapSlot,
} from '../src/lib/accessoryForm.ts'
import { emptyItem, emptyPart, itemsPayload, valuesFromQuotation, type ItemRow } from '../src/lib/quotationForm.ts'

const acc = (id: string, name: string, type: string, extra: Partial<AccessoryBrief> = {}): AccessoryBrief => ({
  product_id: id,
  product_code: `KENWOOD-${id}`,
  name,
  accessory_type: type as AccessoryBrief['accessory_type'],
  inclusion_label: null,
  unit: 'Nos',
  sale_price: null,
  rental_price: null,
  hsn_code: null,
  sac_code: null,
  active: true,
  ...extra,
})

const BATTERY = acc('P1', 'Battery KNB-45L', 'Battery', { inclusion_label: 'Li-on Battery' })
const BATTERY_IS = acc('P2', 'Intrinsically Safe Battery', 'Battery')
const CLIP = acc('P3', 'Belt Clip KBH-18', 'Belt Clip', { inclusion_label: 'Belt Clip' })
const OLD = acc('P4', 'Old Battery', 'Battery', { active: false })
const EARPIECE = acc('P5', 'Earpiece EMC-12', 'Earpiece/Headset', { inclusion_label: 'Earpiece', sale_price: 1200, rental_price: 50 })
const CASE = acc('P6', 'Leather Case', 'Carrying Case', { inclusion_label: 'Leather Carrying Case' })

const slot = (position: number, type: string, label: string, def: AccessoryBrief | null, options: AccessoryBrief[]): QuoteOptionSlot => ({
  slot_id: `s${position}`,
  position,
  slot_type: type as QuoteOptionSlot['slot_type'],
  label,
  qty: 1,
  default: def,
  options,
})

const SLOTS = [
  slot(1, 'Battery', 'Li-on Battery', BATTERY, [BATTERY, BATTERY_IS, OLD]),
  slot(2, 'Belt Clip', 'Belt Clip', CLIP, [CLIP]),
  slot(3, 'Antenna', 'Antenna', null, []),
  slot(4, 'Carrying Case', 'Leather Carrying Case', CASE, [CASE]),
]
const OPTIONS: QuoteOptions = {
  product_id: 'RADIO',
  verified: true,
  slots: SLOTS,
  extras: [BATTERY, BATTERY_IS, CLIP, EARPIECE, CASE],
  kits: [],
  inclusions_text: '',
}

const radio = (): ItemRow => ({
  ...emptyItem(),
  description: 'Rental Charges for Walkie-talkie',
  product_id: 'RADIO',
  quantity: '2',
  rate: '900',
  duration: '12',
  sac_code: '997316',
})

test('picking a model fills the standard set and the "along with" text', () => {
  const row = fillFromOptions(radio(), OPTIONS)
  assert.deepEqual(
    row.inclusions.map((i) => [i.label, i.product_id, i.source]),
    [
      ['Li-on Battery', 'P1', 'default'],
      ['Belt Clip', 'P3', 'default'],
      ['Leather Carrying Case', 'P6', 'default'],
    ],
  )
  assert.equal(inclusionsText(row.inclusions), 'along with Li-on Battery, Belt Clip, Leather Carrying Case')
  assert.equal(
    describedText(row.description, row.inclusions),
    'Rental Charges for Walkie-talkie, along with Li-on Battery, Belt Clip, Leather Carrying Case',
  )
  assert.ok(row.linkKey)
  assert.equal(row.origin?.source, 'standard')
  assert.equal(row.origin?.default.rate, 900)
  assert.equal('quantity' in (row.origin?.default ?? {}), false)
  assert.deepEqual(lineChanges(row), [])
  // A product without slots stays an ordinary line (no origin) but keeps its link key for kits.
  const plain = fillFromOptions(radio(), { slots: [] })
  assert.equal(plain.origin, null)
  assert.ok(plain.linkKey)
})

test('swaps offer only active compatible options; swapping or removing marks the line changed', () => {
  assert.deepEqual(slotOptions(SLOTS[0]).map((a) => a.product_id), ['P1', 'P2'])
  const row = fillFromOptions(radio(), OPTIONS)
  const swapped = swapSlot(row, SLOTS, SLOTS[0], BATTERY_IS)
  assert.equal(slotInclusion(swapped, SLOTS[0])?.source, 'swapped')
  assert.equal(swapped.inclusions[0].product_id, 'P2')
  assert.deepEqual(lineChanges(swapped), ['inclusions'])
  // Back to the slot default is not a change.
  assert.deepEqual(lineChanges(swapSlot(swapped, SLOTS, SLOTS[0], BATTERY)), [])
  const removed = swapSlot(row, SLOTS, SLOTS[1], null)
  assert.deepEqual(removed.inclusions.map((i) => i.label), ['Li-on Battery', 'Leather Carrying Case'])
  assert.deepEqual(lineChanges(removed), ['inclusions'])
  // Re-filling an empty slot keeps slot order.
  assert.deepEqual(swapSlot(removed, SLOTS, SLOTS[1], CLIP).inclusions.map((i) => i.label), [
    'Li-on Battery',
    'Belt Clip',
    'Leather Carrying Case',
  ])
})

test('an extra is either a priced line under the radio or an Included inclusion', () => {
  const main = fillFromOptions(radio(), OPTIONS)
  const items = [main, { ...emptyItem(), description: 'Base Station', product_id: 'BS', rate: '5000' }]
  assert.deepEqual(extrasFor(OPTIONS, items, 0).map((a) => a.product_id), ['P2', 'P5'])

  const charged = addExtra(items, 0, EARPIECE, 'charged', 'Rental')
  assert.equal(charged.length, 3)
  const line = charged[1]
  assert.equal(line.description, 'Earpiece EMC-12')
  assert.equal(line.rate, '50') // the master rental price for a Rental part
  assert.equal(line.quantity, '2')
  assert.equal(line.group_no, main.group_no)
  assert.equal(line.linkKey, main.linkKey)
  assert.equal(line.origin?.source, 'extra')
  assert.deepEqual(lineChanges(line), [])
  assert.equal(charged[2].description, 'Base Station')
  assert.deepEqual(extrasFor(OPTIONS, charged, 0).map((a) => a.product_id), ['P2'])

  const included = addExtra(items, 0, EARPIECE, 'included', 'Rental')
  assert.equal(included.length, 2)
  assert.deepEqual(included[0].inclusions.at(-1), {
    slot_type: 'Earpiece/Headset',
    label: 'Earpiece',
    inclusion_label: 'Earpiece',
    product_id: 'P5',
    product_code: 'KENWOOD-P5',
    name: 'Earpiece EMC-12',
    qty: 1,
    source: 'extra',
  })
  assert.deepEqual(lineChanges(included[0]), ['inclusions'])
  // A missing master price stays blank.
  assert.equal(addExtra(items, 0, BATTERY_IS, 'charged', 'Outright Sale')[1].rate, '')
})

const kitLine = (id: string, description: string, qty: number, rate: number | null, unit = 'Nos') => ({
  description,
  product_id: id,
  product_code: `GENERIC-${id}`,
  quantity: qty,
  unit,
  rate,
  hsn_code: '852560111',
  sac_code: null,
  remark: "You need to buy these items because these items can't be reused.",
  origin: {
    source: 'kit' as const,
    kit_id: 'KIT-AMP',
    kit_item_id: `ki-${id}`,
    link_key: null,
    default: { description, quantity: qty, unit, rate, hsn_code: '852560111', sac_code: null, remark: "You need to buy these items because these items can't be reused." },
  },
})

const AMP_KIT: KitExpansion = {
  kit_id: 'KIT-AMP',
  kit_name: 'Amplifier installation kit',
  target_sale_type: 'Outright Sale',
  part_title: 'Outright offer for accessories of Public Mobile Radio Trunking System',
  units: 2,
  lines: [
    kitLine('A1', 'Antenna for Amplifier', 10, 4200),
    kitLine('A2', 'RF Cable for Amplifier', 300, 395, 'Mtrs'),
    kitLine('A3', 'Installation charges for Amplifier', 2, null),
  ],
  skipped: [],
}

test('a kit creates the Outright Sale part as Part A and the others move down a letter', () => {
  const rental = { ...emptyPart('Rental', 'Rental offer'), items: [{ ...radio(), linkKey: 'L1' }] }
  const parts = applyKit([rental], AMP_KIT, 'L1')
  assert.equal(parts.length, 2)
  assert.equal(parts[0].category, 'Outright Sale')
  assert.equal(parts[0].title, AMP_KIT.part_title)
  assert.equal(parts[1], rental)
  assert.deepEqual(parts[0].groups, [{ group_no: 1, title: 'Amplifier installation kit' }])
  assert.deepEqual(
    parts[0].items.map((r) => [r.description, r.quantity, r.rate, r.group_no, r.linkKey, r.origin?.units]),
    [
      ['Antenna for Amplifier', '10', '4200', 1, 'L1', 2],
      ['RF Cable for Amplifier', '300', '395', 1, 'L1', 2],
      ['Installation charges for Amplifier', '2', '', 1, 'L1', 2],
    ],
  )
  assert.deepEqual(linkedKits(parts), [{ linkKey: 'L1', kitId: 'KIT-AMP', kitName: 'Amplifier installation kit', units: 2 }])

  // A second kit (another main line) joins the existing Outright part in a new group.
  const bs: KitExpansion = { ...AMP_KIT, kit_id: 'KIT-BS', kit_name: 'Base Station installation kit', units: 1, lines: [kitLine('B1', 'Antenna for Base Station', 1, 4200)] }
  const both = applyKit(parts, bs, 'L2')
  assert.equal(both.length, 2)
  assert.deepEqual(both[0].groups.map((g) => [g.group_no, g.title]), [
    [1, 'Amplifier installation kit'],
    [2, 'Base Station installation kit'],
  ])
  assert.equal(both[0].items.at(-1)?.group_no, 2)

  // Re-applying the same kit replaces its lines in place.
  const again = applyKit(both, { ...AMP_KIT, units: 1, lines: [kitLine('A1', 'Antenna for Amplifier', 5, 4200)] }, 'L1')
  assert.deepEqual(again[0].items.map((r) => [r.description, r.quantity]), [
    ['Antenna for Amplifier', '5'],
    ['Antenna for Base Station', '1'],
  ])
})

test('an existing Outright part is reused and its blank placeholder row dropped', () => {
  const outright = emptyPart('Outright Sale', 'Accessories')
  const rental = { ...emptyPart('Rental'), items: [radio()] }
  const parts = applyKit([rental, outright], AMP_KIT, 'L1')
  assert.equal(parts.length, 2)
  assert.equal(parts[1].items.length, 3)
  assert.deepEqual(parts[1].groups, [{ group_no: 1, title: 'Amplifier installation kit' }])
})

test('a quantity update rescales only the linked kit quantities and keeps typed rates', () => {
  let parts = applyKit([{ ...emptyPart('Rental'), items: [radio()] }], AMP_KIT, 'L1')
  parts[0] = { ...parts[0], items: parts[0].items.map((r, i) => (i === 0 ? { ...r, rate: '4000' } : r)) }
  const [kit] = linkedKits(parts)
  parts = rescaleKit(parts, kit.linkKey, kit.kitId, 3)
  assert.deepEqual(parts[0].items.map((r) => [r.quantity, r.rate]), [
    ['15', '4000'],
    ['450', '395'],
    ['3', ''],
  ])
  assert.equal(linkedKits(parts)[0].units, 3)
  // The snapshot follows, so only the typed rate shows as changed.
  assert.deepEqual(lineChanges(parts[0].items[0]), ['rate'])
  assert.deepEqual(lineChanges(parts[0].items[1]), [])
  // A typed quantity is a change.
  assert.deepEqual(lineChanges({ ...parts[0].items[1], quantity: '400' }), ['quantity'])
})

test('blank rates are listed with their printed numbers and sent as null', () => {
  const parts = applyKit([{ ...emptyPart('Rental'), items: [radio(), { ...radio(), rate: '' }] }], AMP_KIT, 'L1')
  assert.deepEqual(blankRateLines(parts), ['Part A 03', 'Part B 02'])
  assert.deepEqual(blankRateLines([parts[1]]), ['02'])
  const payload = itemsPayload(parts[0].items)
  assert.equal(payload[2].rate, null)
  assert.equal(payload[0].rate, '4200')
  assert.equal(payload[0].link_key, 'L1')
  assert.equal(payload[0].origin?.source, 'kit')
  assert.deepEqual(
    savedBlankRateLines([
      { letter: 'A', items: [{ rate: 10, sr: '1a.', position: 1 }, { rate: null, sr: '2a.', position: 2 }] },
      { letter: 'B', items: [{ rate: null, sr: '01.', position: 3 }] },
    ]),
    ['Part A 2a', 'Part B 01'],
  )
})

test('a saved line keeps its snapshot, link key and blank rate when opened for editing', () => {
  const main = fillFromOptions(radio(), OPTIONS)
  const [saved] = itemsPayload([{ ...main, rate: '' }])
  const values = valuesFromQuotation({
    quotation_id: 'q',
    subject: 'Radios',
    category: 'Rental',
    items: [],
    terms: [],
    scope_clauses: [],
    parts: [
      {
        part_id: 'p',
        position: 1,
        letter: 'A',
        category: 'Rental',
        title: null,
        show_tax: true,
        note: null,
        groups: [],
        terms: [],
        scope_clauses: [],
        items: [{ ...saved, item_id: 'i', quotation_id: 'q', unit: 'Nos', duration: 12, line_total: 0, position: 1 }],
      },
    ],
  } as never)
  const row = values.parts[0].items[0]
  assert.equal(row.rate, '')
  assert.equal(row.linkKey, main.linkKey)
  assert.deepEqual(row.inclusions, main.inclusions)
  assert.deepEqual(lineChanges(row), ['rate'])
})
