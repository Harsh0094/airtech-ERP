import { useState, type FormEvent } from 'react'
import { QUOTATION_CATEGORIES, type QuotationCategory } from '../../api/constants'
import { quotationTermsApi } from '../../api/quotationTerms'
import type { SubjectTemplate, SubjectTemplateInput } from '../../api/types'
import { Button, Card, ErrorBanner, Field, Input, Loading, PageHeader, Select, StatusBadge, Table, Td, Th } from '../../components/ui'
import { saleTypeLabel } from '../../lib/quotationForm'
import { useAction, useAsync } from '../../lib/useAsync'

// DD-016 rule 4: starting subjects offered on the quotation form. Never deleted, only deactivated.

const EMPTY: SubjectTemplateInput = { subject_text: '', sale_type: null, display_order: 0 }

export function SubjectTemplatesPage() {
  const templates = useAsync(() => quotationTermsApi.subjectTemplates(false), [])
  const { pending, error, run } = useAction()
  const [editing, setEditing] = useState<{ id: string | null; values: SubjectTemplateInput } | null>(null)

  async function save(ev: FormEvent) {
    ev.preventDefault()
    if (!editing) return
    const body = { ...editing.values, display_order: Number(editing.values.display_order) || 0 }
    const saved = await run(() =>
      editing.id
        ? quotationTermsApi.updateSubjectTemplate(editing.id, body)
        : quotationTermsApi.createSubjectTemplate(body),
    )
    if (saved) {
      setEditing(null)
      void templates.reload()
    }
  }

  async function toggle(t: SubjectTemplate) {
    const saved = await run(() => quotationTermsApi.setSubjectTemplateActive(t.template_id, !t.is_active))
    if (saved) void templates.reload()
  }

  const set = (patch: Partial<SubjectTemplateInput>) =>
    editing && setEditing({ ...editing, values: { ...editing.values, ...patch } })

  return (
    <>
      <PageHeader
        title="Quotation subjects"
        subtitle="Starting subjects offered in the quotation form. Sales can still edit the subject after picking one."
        actions={
          <Button onClick={() => setEditing({ id: null, values: EMPTY })} disabled={!!editing}>
            + Add subject
          </Button>
        }
      />
      <ErrorBanner error={templates.error ?? error} className="mb-4" />

      {editing && (
        <Card title={editing.id ? 'Edit subject' : 'New subject'} className="mb-6">
          <form onSubmit={save} className="grid grid-cols-1 items-end gap-4 md:grid-cols-6">
            <Field label="Subject" required className="md:col-span-3">
              <Input
                value={editing.values.subject_text}
                onChange={(e) => set({ subject_text: e.target.value })}
                required
                maxLength={1000}
                autoFocus
              />
            </Field>
            <Field label="Sale type" hint="Listed first for this sale type.">
              <Select
                value={editing.values.sale_type ?? ''}
                onChange={(e) => set({ sale_type: (e.target.value || null) as QuotationCategory | null })}
                options={QUOTATION_CATEGORIES.map((c) => ({ value: c, label: saleTypeLabel(c) }))}
                placeholder="Any"
              />
            </Field>
            <Field label="Order">
              <Input
                type="number"
                min="0"
                value={editing.values.display_order}
                onChange={(e) => set({ display_order: Number(e.target.value) })}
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

      {templates.loading && !templates.data ? (
        <Loading />
      ) : (
        <Card bodyClassName="p-0">
          <Table>
            <thead>
              <tr>
                <Th align="right">Order</Th>
                <Th>Subject</Th>
                <Th>Sale type</Th>
                <Th>Status</Th>
                <Th />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(templates.data ?? []).map((t) => (
                <tr key={t.template_id} className={t.is_active ? '' : 'opacity-60'}>
                  <Td align="right">{t.display_order}</Td>
                  <Td>{t.subject_text}</Td>
                  <Td>{t.sale_type ? saleTypeLabel(t.sale_type) : 'Any'}</Td>
                  <Td>
                    <StatusBadge status={t.is_active ? 'Active' : 'Inactive'} />
                  </Td>
                  <Td align="right" className="whitespace-nowrap">
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() =>
                        setEditing({
                          id: t.template_id,
                          values: { subject_text: t.subject_text, sale_type: t.sale_type, display_order: t.display_order },
                        })
                      }
                    >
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
