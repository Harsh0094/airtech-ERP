import { useState, type FormEvent } from 'react'
import { TERM_TYPES, type TermType } from '../../api/constants'
import { quotationTermsApi } from '../../api/quotationTerms'
import type { TermOption, TermOptionInput } from '../../api/types'
import { Button, Card, ErrorBanner, Field, Input, Loading, PageHeader, StatusBadge, Table, Td, Th } from '../../components/ui'
import { useAction, useAsync } from '../../lib/useAsync'

// DD-011: the Payment and Billing presets offered on the quotation form. Never deleted, only deactivated.

export function TermOptionsPage() {
  const options = useAsync(() => quotationTermsApi.options(undefined, false), [])
  const { pending, error, run } = useAction()
  const [editing, setEditing] = useState<{ id: string | null; values: TermOptionInput } | null>(null)

  async function save(ev: FormEvent) {
    ev.preventDefault()
    if (!editing) return
    const body = { ...editing.values, sort_order: Number(editing.values.sort_order) || 0 }
    const saved = await run(() =>
      editing.id ? quotationTermsApi.updateOption(editing.id, body) : quotationTermsApi.createOption(body),
    )
    if (saved) {
      setEditing(null)
      void options.reload()
    }
  }

  async function toggle(o: TermOption) {
    const saved = await run(() => quotationTermsApi.setOptionActive(o.option_id, !o.is_active))
    if (saved) void options.reload()
  }

  const startNew = (term_type: TermType) => setEditing({ id: null, values: { term_type, term_value: '', sort_order: 0 } })

  return (
    <>
      <PageHeader title="Payment & Billing terms" subtitle="Presets offered in the quotation form's Payment and Billing dropdowns." />
      <ErrorBanner error={options.error ?? error} className="mb-4" />

      {editing && (
        <Card title={editing.id ? `Edit ${editing.values.term_type} option` : `New ${editing.values.term_type} option`} className="mb-6">
          <form onSubmit={save} className="grid grid-cols-1 items-end gap-4 md:grid-cols-6">
            <Field label="Value" required className="md:col-span-4">
              <Input
                value={editing.values.term_value}
                onChange={(e) => setEditing({ ...editing, values: { ...editing.values, term_value: e.target.value } })}
                required
                maxLength={120}
                autoFocus
              />
            </Field>
            <Field label="Sort order">
              <Input
                type="number"
                min="0"
                value={editing.values.sort_order}
                onChange={(e) => setEditing({ ...editing, values: { ...editing.values, sort_order: Number(e.target.value) } })}
              />
            </Field>
            <div className="flex gap-2">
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

      {options.loading && !options.data ? (
        <Loading />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {TERM_TYPES.map((type) => (
            <Card
              key={type}
              title={`${type} terms`}
              bodyClassName="p-0"
              actions={
                <Button size="sm" variant="secondary" onClick={() => startNew(type)} disabled={!!editing}>
                  + Add
                </Button>
              }
            >
              <Table>
                <thead>
                  <tr>
                    <Th align="right">Order</Th>
                    <Th>Value</Th>
                    <Th>Status</Th>
                    <Th />
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(options.data ?? [])
                    .filter((o) => o.term_type === type)
                    .map((o) => (
                      <tr key={o.option_id} className={o.is_active ? '' : 'opacity-60'}>
                        <Td align="right">{o.sort_order}</Td>
                        <Td>{o.term_value}</Td>
                        <Td>
                          <StatusBadge status={o.is_active ? 'Active' : 'Inactive'} />
                        </Td>
                        <Td align="right" className="whitespace-nowrap">
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() =>
                              setEditing({
                                id: o.option_id,
                                values: { term_type: o.term_type, term_value: o.term_value, sort_order: o.sort_order },
                              })
                            }
                          >
                            Edit
                          </Button>{' '}
                          <Button size="sm" variant="secondary" onClick={() => void toggle(o)} disabled={pending}>
                            {o.is_active ? 'Deactivate' : 'Activate'}
                          </Button>
                        </Td>
                      </tr>
                    ))}
                </tbody>
              </Table>
            </Card>
          ))}
        </div>
      )}
    </>
  )
}
