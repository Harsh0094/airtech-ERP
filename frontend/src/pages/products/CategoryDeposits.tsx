import { useState } from 'react'
import { productsApi } from '../../api/products'
import type { ProductCategory } from '../../api/types'
import { Button, Card, ErrorBanner, Input } from '../../components/ui'
import { formatMoney } from '../../lib/format'
import { useAction } from '../../lib/useAsync'

const without = (values: Record<string, string>, key: string) =>
  Object.fromEntries(Object.entries(values).filter(([k]) => k !== key))

/**
 * 6d: security deposit per unit of each product category (Rental quotations: qty × deposit,
 * no GST). Store Manager / Admin edit it; every change is audited. A product may override it.
 * Saved quotations keep their snapshot.
 */
export function CategoryDeposits({ categories, onSaved }: { categories: ProductCategory[]; onSaved: () => void }) {
  const [editing, setEditing] = useState<Record<string, string>>({})
  const save = useAction()

  const submit = async (c: ProductCategory) => {
    const value = Number(editing[c.category_id])
    if (!(value >= 0)) return
    if (await save.run(() => productsApi.updateCategory(c.category_id, { deposit_per_unit: value }))) {
      setEditing((e) => without(e, c.category_id))
      onSaved()
    }
  }

  return (
    <Card title="Security deposit per unit, by category" className="mt-6">
      <p className="mb-3 text-sm text-slate-600">
        Used on Rental quotation parts: deposit = quantity × deposit per unit, with no GST. A product can override its
        category on its own page. Quotations already saved keep their values.
      </p>
      <ErrorBanner error={save.error} className="mb-3" />
      <ul className="divide-y divide-slate-100 text-sm">
        {categories
          .filter((c) => c.active)
          .map((c) => {
            const draft = editing[c.category_id]
            return (
              <li key={c.category_id} className="flex flex-wrap items-center gap-3 py-2">
                <span className="w-40 font-medium text-slate-800">{c.name}</span>
                {draft === undefined ? (
                  <>
                    <span className="w-32 tabular-nums">{formatMoney(c.deposit_per_unit ?? 0)}</span>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => setEditing((e) => ({ ...e, [c.category_id]: String(c.deposit_per_unit ?? 0) }))}
                    >
                      Edit
                    </Button>
                  </>
                ) : (
                  <>
                    <Input
                      className="w-32"
                      type="number"
                      min="0"
                      step="0.01"
                      value={draft}
                      onChange={(ev) => setEditing((e) => ({ ...e, [c.category_id]: ev.target.value }))}
                      aria-label={`${c.name} deposit per unit`}
                    />
                    <Button size="sm" onClick={() => void submit(c)} loading={save.pending}>
                      Save
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => setEditing((e) => without(e, c.category_id))}
                    >
                      Cancel
                    </Button>
                  </>
                )}
              </li>
            )
          })}
      </ul>
    </Card>
  )
}

/**
 * DD-021 (#18): the "along with ..." text of each category (e.g. Amplifier: "N-male Connectors,
 * T-Connectors, …"). Picking a product of the category in a quotation adds it to the line's
 * description; a product can override it. Saved quotations keep their text. Audited.
 */
export function CategoryAlongWith({ categories, onSaved }: { categories: ProductCategory[]; onSaved: () => void }) {
  const [editing, setEditing] = useState<Record<string, string>>({})
  const save = useAction()

  const submit = async (c: ProductCategory) => {
    const value = (editing[c.category_id] ?? '').trim()
    if (await save.run(() => productsApi.updateCategory(c.category_id, { along_with_text: value || null }))) {
      setEditing((e) => without(e, c.category_id))
      onSaved()
    }
  }

  return (
    <Card title={'"Along with" text, by category'} className="mt-6">
      <p className="mb-3 text-sm text-slate-600">
        Added to a quotation line when a product of the category is picked, e.g. "Amplifier along with N-male Connectors,
        …". Leave it empty where a standard accessory set already prints the "along with" list (handsets).
      </p>
      <ErrorBanner error={save.error} className="mb-3" />
      <ul className="divide-y divide-slate-100 text-sm">
        {categories
          .filter((c) => c.active)
          .map((c) => {
            const draft = editing[c.category_id]
            return (
              <li key={c.category_id} className="flex flex-wrap items-center gap-3 py-2">
                <span className="w-40 font-medium text-slate-800">{c.name}</span>
                {draft === undefined ? (
                  <>
                    <span className="min-w-0 flex-1 text-slate-700">{c.along_with_text || '—'}</span>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => setEditing((e) => ({ ...e, [c.category_id]: c.along_with_text ?? '' }))}
                    >
                      Edit
                    </Button>
                  </>
                ) : (
                  <>
                    <Input
                      className="min-w-0 flex-1"
                      value={draft}
                      maxLength={500}
                      onChange={(ev) => setEditing((e) => ({ ...e, [c.category_id]: ev.target.value }))}
                      aria-label={`${c.name} along with text`}
                    />
                    <Button size="sm" onClick={() => void submit(c)} loading={save.pending}>
                      Save
                    </Button>
                    <Button size="sm" variant="secondary" onClick={() => setEditing((e) => without(e, c.category_id))}>
                      Cancel
                    </Button>
                  </>
                )}
              </li>
            )
          })}
      </ul>
    </Card>
  )
}
