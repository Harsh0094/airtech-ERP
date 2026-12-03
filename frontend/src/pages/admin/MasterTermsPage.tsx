import { useState, type FormEvent } from 'react'
import { TERM_APPLICABILITY } from '../../api/constants'
import { quotationTermsApi } from '../../api/quotationTerms'
import type { MasterTerm, MasterTermInput } from '../../api/types'
import { Button, Card, EmptyState, ErrorBanner, Field, Input, Loading, PageHeader, StatusBadge, Table, Td, Textarea, Th } from '../../components/ui'
import { useAction, useAsync } from '../../lib/useAsync'

// DD-011: Admin-managed master T&C clauses. Clauses are never deleted, only deactivated.
// Changes reach new quotations only: saved quotations keep their snapshot.

const EMPTY: MasterTermInput = {
  term_name: '',
  term_text: '',
  applicable_outright_sale: false,
  applicable_airtime_frequency: false,
  applicable_rental: false,
  applicable_camc: false,
  applicable_namc: false,
  applicable_accessories: false,
  display_order: 0,
}

const toInput = (t: MasterTerm): MasterTermInput => ({
  term_name: t.term_name,
  term_text: t.term_text,
  applicable_outright_sale: t.applicable_outright_sale,
  applicable_airtime_frequency: t.applicable_airtime_frequency,
  applicable_rental: t.applicable_rental,
  applicable_camc: t.applicable_camc,
  applicable_namc: t.applicable_namc,
  applicable_accessories: t.applicable_accessories,
  display_order: t.display_order,
})

export function MasterTermsPage() {
  const terms = useAsync(() => quotationTermsApi.listMaster(), [])
  const { pending, error, run } = useAction()
  const [editing, setEditing] = useState<{ id: string | null; values: MasterTermInput } | null>(null)

  async function save(ev: FormEvent) {
    ev.preventDefault()
    if (!editing) return
    const body = { ...editing.values, display_order: Number(editing.values.display_order) || 0 }
    const saved = await run(() =>
      editing.id ? quotationTermsApi.updateMaster(editing.id, body) : quotationTermsApi.createMaster(body),
    )
    if (saved) {
      setEditing(null)
      void terms.reload()
    }
  }

  async function toggle(t: MasterTerm) {
    const saved = await run(() => quotationTermsApi.setMasterActive(t.term_id, !t.is_active))
    if (saved) void terms.reload()
  }

  const set = <K extends keyof MasterTermInput>(key: K, value: MasterTermInput[K]) =>
    setEditing((e) => (e ? { ...e, values: { ...e.values, [key]: value } } : e))

  return (
    <>
      <PageHeader
        title="Terms & Conditions master"
        subtitle="Clauses added automatically to new quotations of the ticked sale types, in display order. Saved quotations are not affected."
        actions={
          <Button onClick={() => setEditing({ id: null, values: EMPTY })} disabled={!!editing}>
            + Add clause
          </Button>
        }
      />
      <ErrorBanner error={terms.error ?? error} className="mb-4" />

      {editing && (
        <Card title={editing.id ? 'Edit clause' : 'New clause'} className="mb-6">
          <form onSubmit={save} className="space-y-4">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
              <Field label="Name" required className="md:col-span-3">
                <Input value={editing.values.term_name} onChange={(e) => set('term_name', e.target.value)} required maxLength={200} autoFocus />
              </Field>
              <Field label="Display order">
                <Input
                  type="number"
                  min="0"
                  value={editing.values.display_order}
                  onChange={(e) => set('display_order', Number(e.target.value))}
                />
              </Field>
            </div>
            <Field label="Clause text" required>
              <Textarea value={editing.values.term_text} onChange={(e) => set('term_text', e.target.value)} required rows={3} />
            </Field>
            <fieldset>
              <legend className="mb-1 text-sm font-medium text-slate-700">Applies to sale types</legend>
              <div className="flex flex-wrap gap-4">
                {TERM_APPLICABILITY.map(({ category, field }) => (
                  <label key={field} className="flex items-center gap-1.5 text-sm text-slate-700">
                    <input type="checkbox" checked={editing.values[field]} onChange={(e) => set(field, e.target.checked)} />
                    {category}
                  </label>
                ))}
              </div>
            </fieldset>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setEditing(null)}>
                Cancel
              </Button>
              <Button type="submit" loading={pending}>
                Save
              </Button>
            </div>
          </form>
        </Card>
      )}

      {terms.loading && !terms.data ? (
        <Loading />
      ) : !terms.data?.length ? (
        <EmptyState title="No clauses yet">Add the first clause to start filling quotation terms automatically.</EmptyState>
      ) : (
        <Card bodyClassName="p-0">
          <Table>
            <thead>
              <tr>
                <Th align="right">Order</Th>
                <Th>Clause</Th>
                <Th>Sale types</Th>
                <Th>Status</Th>
                <Th />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {terms.data.map((t) => (
                <tr key={t.term_id} className={t.is_active ? '' : 'opacity-60'}>
                  <Td align="right">{t.display_order}</Td>
                  <Td>
                    <div className="font-medium text-slate-900">{t.term_name}</div>
                    <div className="whitespace-pre-wrap text-xs text-slate-500">{t.term_text}</div>
                  </Td>
                  <Td className="text-xs">
                    {TERM_APPLICABILITY.filter(({ field }) => t[field])
                      .map(({ category }) => category)
                      .join(', ') || '—'}
                  </Td>
                  <Td>
                    <StatusBadge status={t.is_active ? 'Active' : 'Inactive'} />
                  </Td>
                  <Td align="right" className="whitespace-nowrap">
                    <Button size="sm" variant="secondary" onClick={() => setEditing({ id: t.term_id, values: toInput(t) })}>
                      Edit
                    </Button>{' '}
                    <Button size="sm" variant="secondary" onClick={() => void toggle(t)} disabled={pending}>
                      {t.is_active ? 'Deactivate' : 'Activate'}
                    </Button>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card>
      )}
    </>
  )
}
