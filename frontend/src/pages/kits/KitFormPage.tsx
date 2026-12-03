import { useState, type FormEvent } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { kitsApi } from '../../api/accessories'
import { QUOTATION_CATEGORIES, type QuotationCategory } from '../../api/constants'
import { productsApi } from '../../api/products'
import type { Kit, KitInput, Product } from '../../api/types'
import { ChangeLog } from '../../components/ChangeLog'
import { Button, Card, ErrorBanner, Field, Input, Loading, PageHeader, Select, Textarea } from '../../components/ui'
import { moveItem } from '../../lib/accessoryMaster'
import { formatMoney } from '../../lib/format'
import { useAction, useAsync } from '../../lib/useAsync'
import { ProductPicker } from '../quotations/ItemPickers'

const DEFAULT_TITLE = 'Outright offer for accessories of Public Mobile Radio Trunking System'

interface ItemRow {
  key: string
  product_id: string
  label: string
  price: number | null
  qty_per_unit: string
  unit: string
}

interface FormState {
  name: string
  target: 'category' | 'product'
  applies_category_id: string
  applies_product_id: string
  applies_product_label: string
  target_sale_type: QuotationCategory
  part_title: string
  default_remark: string
  items: ItemRow[]
}

let rowKey = 0
const key = () => `k${++rowKey}`

function toForm(k: Kit | null): FormState {
  if (!k) {
    return {
      name: '',
      target: 'category',
      applies_category_id: '',
      applies_product_id: '',
      applies_product_label: '',
      target_sale_type: 'Outright Sale',
      part_title: DEFAULT_TITLE,
      default_remark: '',
      items: [],
    }
  }
  return {
    name: k.name,
    target: k.applies_product_id ? 'product' : 'category',
    applies_category_id: k.applies_category_id ?? '',
    applies_product_id: k.applies_product_id ?? '',
    applies_product_label: k.applies_product ?? '',
    target_sale_type: k.target_sale_type,
    part_title: k.part_title,
    default_remark: k.default_remark ?? '',
    items: k.items.map((i) => ({
      key: key(),
      product_id: i.product_id,
      label: `${i.name ?? ''}${i.active ? '' : ' (inactive)'}`,
      price: k.target_sale_type === 'Rental' ? i.rental_price : i.sale_price,
      qty_per_unit: String(i.qty_per_unit),
      unit: i.unit,
    })),
  }
}

export function KitFormPage() {
  const { id } = useParams()
  const existing = useAsync(() => (id ? kitsApi.get(id) : Promise.resolve(null)), [id])
  if (id && !existing.data) return existing.error ? <ErrorBanner error={existing.error} /> : <Loading />
  return <KitForm key={id ?? 'new'} id={id} kit={existing.data} />
}

function KitForm({ id, kit }: { id: string | undefined; kit: Kit | null }) {
  const navigate = useNavigate()
  const [form, setForm] = useState<FormState>(() => toForm(kit))
  const [errors, setErrors] = useState<string[]>([])
  const categories = useAsync(() => productsApi.categories(), [])
  const history = useAsync(() => (id ? kitsApi.history(id) : Promise.resolve([])), [id])
  const save = useAction()

  const set = <K extends keyof FormState>(field: K, value: FormState[K]) => setForm({ ...form, [field]: value })
  const setItem = (index: number, patch: Partial<ItemRow>) =>
    set('items', form.items.map((r, i) => (i === index ? { ...r, ...patch } : r)))
  const addItem = (p: Product) =>
    set('items', [
      ...form.items,
      {
        key: key(),
        product_id: p.product_id,
        label: p.name,
        price: form.target_sale_type === 'Rental' ? p.rental_price : p.sale_price,
        qty_per_unit: '1',
        unit: p.unit || 'Nos',
      },
    ])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const problems: string[] = []
    if (!form.name.trim()) problems.push('Name is required')
    if (form.target === 'category' && !form.applies_category_id) problems.push('Choose the category')
    if (form.target === 'product' && !form.applies_product_id) problems.push('Choose the product')
    if (!form.part_title.trim()) problems.push('Part title is required')
    if (form.items.length === 0) problems.push('Add at least one item')
    form.items.forEach((r, i) => {
      if (!(Number(r.qty_per_unit) > 0)) problems.push(`Item ${i + 1}: qty per unit must be more than 0`)
    })
    setErrors(problems)
    if (problems.length) return
    const body: KitInput = {
      name: form.name.trim(),
      applies_product_id: form.target === 'product' ? form.applies_product_id : null,
      applies_category_id: form.target === 'category' ? form.applies_category_id : null,
      target_sale_type: form.target_sale_type,
      part_title: form.part_title.trim(),
      default_remark: form.default_remark.trim() || null,
      items: form.items.map((r) => ({ product_id: r.product_id, qty_per_unit: Number(r.qty_per_unit), unit: r.unit.trim() || null })),
    }
    const saved = await save.run(() => (id ? kitsApi.update(id, body) : kitsApi.create(body)))
    if (saved) navigate('/kits')
  }

  return (
    <>
      <PageHeader title={kit ? `Edit ${kit.name}` : 'Add kit'} subtitle={kit && !kit.active ? 'Inactive' : undefined} />
      <ErrorBanner error={categories.error ?? save.error} className="mb-4" />
      {errors.length > 0 && (
        <ul className="mb-4 list-disc pl-5 text-sm text-rose-700">
          {errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}
      <form onSubmit={submit} className="space-y-6">
        <Card title="Kit">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Name" required>
              <Input value={form.name} onChange={(e) => set('name', e.target.value)} maxLength={150} />
            </Field>
            <Field label="Added to a part of type" hint="The form adds the lines to this part, creating it if needed.">
              <Select
                value={form.target_sale_type}
                onChange={(e) => set('target_sale_type', e.target.value as QuotationCategory)}
                options={QUOTATION_CATEGORIES}
              />
            </Field>
            <Field label="Offered when Sales quotes">
              <Select
                value={form.target}
                onChange={(e) => set('target', e.target.value as FormState['target'])}
                options={[
                  { value: 'category', label: 'Any product of a category' },
                  { value: 'product', label: 'One product' },
                ]}
              />
            </Field>
            {form.target === 'category' ? (
              <Field label="Category" required>
                <Select
                  value={form.applies_category_id}
                  onChange={(e) => set('applies_category_id', e.target.value)}
                  placeholder="Select…"
                  options={(categories.data ?? [])
                    .filter((c) => c.active || c.category_id === form.applies_category_id)
                    .map((c) => ({ value: c.category_id, label: c.name }))}
                />
              </Field>
            ) : (
              <Field label="Product" required>
                <ProductPicker
                  categoryId=""
                  label={form.applies_product_label}
                  saleType=""
                  onSelect={(p) => setForm({ ...form, applies_product_id: p.product_id, applies_product_label: p.name })}
                />
              </Field>
            )}
            <Field label="Part title" required hint="Used when the part has to be created, e.g. “Part A: …”." className="sm:col-span-2">
              <Input value={form.part_title} onChange={(e) => set('part_title', e.target.value)} maxLength={255} />
            </Field>
            <Field label="Default remark" hint="Copied onto every line of the kit." className="sm:col-span-2">
              <Textarea value={form.default_remark} onChange={(e) => set('default_remark', e.target.value)} maxLength={1000} rows={2} />
            </Field>
          </div>
        </Card>
        <Card title="Items (quantity per main unit)">
          {form.items.length > 0 && (
            <div className="mb-3 space-y-2">
              {form.items.map((r, i) => (
                <div key={r.key} className="grid grid-cols-12 items-center gap-2 rounded-md bg-slate-50 p-2 text-sm">
                  <span className="col-span-12 sm:col-span-5">
                    {i + 1}. {r.label}
                    <span className="ml-2 text-xs text-slate-500">
                      {r.price === null ? 'Price missing' : `${formatMoney(r.price)} / ${r.unit}`}
                    </span>
                  </span>
                  <Input
                    className="col-span-4 sm:col-span-2"
                    type="number"
                    min={0}
                    step="0.001"
                    value={r.qty_per_unit}
                    onChange={(e) => setItem(i, { qty_per_unit: e.target.value })}
                    aria-label={`Item ${i + 1} qty per unit`}
                  />
                  <Input
                    className="col-span-3 sm:col-span-2"
                    value={r.unit}
                    onChange={(e) => setItem(i, { unit: e.target.value })}
                    maxLength={30}
                    aria-label={`Item ${i + 1} unit`}
                  />
                  <div className="col-span-5 flex justify-end gap-1 sm:col-span-3">
                    <Button size="sm" variant="ghost" onClick={() => set('items', moveItem(form.items, i, -1))} disabled={i === 0} aria-label="Move up">
                      ↑
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => set('items', moveItem(form.items, i, 1))}
                      disabled={i === form.items.length - 1}
                      aria-label="Move down"
                    >
                      ↓
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => set('items', form.items.filter((_, j) => j !== i))} aria-label="Remove item">
                      ✕
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
          <Field label="Add an item" hint="Accessories and products that are active. Quantity is per main unit: 2 Amplifiers double it.">
            <ProductPicker key={form.items.length} categoryId="" label="" saleType={form.target_sale_type} onSelect={addItem} />
          </Field>
        </Card>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => navigate('/kits')}>
            Cancel
          </Button>
          <Button type="submit" loading={save.pending}>
            {id ? 'Save changes' : 'Add kit'}
          </Button>
        </div>
      </form>
      {id && <ChangeLog entries={history.data} />}
    </>
  )
}
