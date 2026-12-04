// QA round 1, step 4 (DD-020): never lose a dirty quotation form on 401.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { REFRESH_BELOW_MS, REFRESH_MIN_GAP_MS, returnPath, shouldRefresh } from '../src/auth/session.ts'
import {
  DRAFT_MAX_AGE_MS,
  clearDraft,
  differs,
  draftStorageKey,
  loadDraft,
  pruneDrafts,
  quotationDraftKey,
  saveDraft,
  type DraftStore,
} from '../src/lib/formDraft.ts'
import { comparableValues, emptyQuotation, reviveFormValues } from '../src/lib/quotationForm.ts'

function memoryStore(): DraftStore & { map: Map<string, string> } {
  const map = new Map<string, string>()
  return {
    map,
    getItem: (k) => map.get(k) ?? null,
    setItem: (k, v) => void map.set(k, v),
    removeItem: (k) => void map.delete(k),
    get length() {
      return map.size
    },
    key: (i) => [...map.keys()][i] ?? null,
  }
}

test('drafts are kept per user and per form, and cleared', () => {
  const store = memoryStore()
  const key = quotationDraftKey('edit', 'q1')
  assert.equal(key, 'quotation:edit:q1')
  saveDraft(store, 'u1', key, { subject: 'Radios' }, '2026-12-04T10:00:00Z', 1000)
  assert.ok(store.map.has(draftStorageKey('u1', key)))
  assert.deepEqual(loadDraft(store, 'u1', key, 2000), { values: { subject: 'Radios' }, savedAt: 1000, base: '2026-12-04T10:00:00Z' })
  assert.equal(loadDraft(store, 'u2', key, 2000), null) // another user never sees it
  assert.equal(loadDraft(store, 'u1', quotationDraftKey('new', 'q1'), 2000), null)
  clearDraft(store, 'u1', key)
  assert.equal(loadDraft(store, 'u1', key, 2000), null)
})

test('drafts older than 7 days or unreadable are dropped', () => {
  const store = memoryStore()
  saveDraft(store, 'u1', 'quotation:new:e1', { a: 1 }, null, 0)
  assert.equal(loadDraft(store, 'u1', 'quotation:new:e1', DRAFT_MAX_AGE_MS + 1), null)
  assert.equal(store.length, 0)
  store.setItem('airtech.draft.u1.quotation:new:e2', '{broken')
  store.setItem('airtech.accessToken', 'not a draft')
  saveDraft(store, 'u1', 'quotation:new:e3', { a: 1 }, null, 100)
  assert.equal(pruneDrafts(store, 200), 1)
  assert.ok(store.map.has('airtech.accessToken'))
})

test('a restored draft gets fresh client ids and compares equal to its content', () => {
  const values = emptyQuotation('Rental')
  const restored = reviveFormValues(JSON.parse(JSON.stringify(values)))
  assert.notEqual(restored.parts[0].key, values.parts[0].key)
  assert.notEqual(restored.parts[0].items[0].rowId, values.parts[0].items[0].rowId)
  assert.equal(differs(comparableValues(restored), comparableValues(values)), false)
  const edited = { ...restored, subject: 'Radios on rent' }
  assert.equal(differs(comparableValues(edited), comparableValues(values)), true)
  // A draft saved before DD-019 fields existed still revives with every row field present.
  const old = JSON.parse(JSON.stringify(values))
  delete old.parts[0].items[0].note
  assert.equal(reviveFormValues(old).parts[0].items[0].note, '')
})

test('sliding session: renew only while active, below 15 minutes and at most once a minute', () => {
  const now = 1_000_000_000
  assert.equal(shouldRefresh(now + REFRESH_BELOW_MS + 1000, now, 0), false) // plenty left
  assert.equal(shouldRefresh(now + 5 * 60 * 1000, now, 0), true)
  assert.equal(shouldRefresh(now + 5 * 60 * 1000, now, now - REFRESH_MIN_GAP_MS + 1), false) // just tried
  assert.equal(shouldRefresh(now - 1, now, 0), false) // expired: cannot be renewed
  assert.equal(shouldRefresh(null, now, 0), false)
})

test('an expired session returns to the same page after sign-in', () => {
  assert.equal(returnPath('/quotations/new', '?enquiry=e1'), '/quotations/new?enquiry=e1')
  assert.equal(returnPath('/quotations/q1/edit', ''), '/quotations/q1/edit')
  assert.equal(returnPath('/login', '?expired=1'), null)
})
