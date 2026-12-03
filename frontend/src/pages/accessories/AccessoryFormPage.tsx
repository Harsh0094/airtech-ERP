import { useState, type FormEvent } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { accessoriesApi } from '../../api/accessories'
import { ACCESSORY_TYPES, ACCESSORY_UNITS, type AccessoryType } from '../../api/constants'
import type { AccessoryInput, Product } from '../../api/types'
import { ChangeLog } from '../../components/ChangeLog'
import { Button, Card, ErrorBanner, Field, Input, Loading, PageHeader, Select, Textarea } from '../../components/ui'
import { useAction, useAsync } from '../../lib/useAsync'

interface FormState {
  code: string
  name: string
  accessory_type: AccessoryType | ''
  brand: string
  unit: 'Nos' | 'Mtrs'
  sale_price: string
  rental_price: string
  hsn_code: string
  sac_code: string
  inclusion_label: string
  description: string
}

const EMPTY: FormState = {
  code: '',
  name: '',
  accessory_type: '',
  brand: 'Generic',
  unit: 'Nos',
  sale_price: '',
  rental_price: '',
  hsn_code: '',
  sac_code: '',
  inclusion_label: '',
  description: '',
}

/** Blank means "price missing": a quotation never fills it in (DD-010). */
const price = (v: string) => (v.trim() === '' ? null : Number(v))
const text = (v: string) => v.trim() || null

function toForm(a: Product): FormState {
  return {
    code: a.product_code,
    name: a.name,
    accessory_type: a.accessory_type ?? '',
    brand: a.brand ?? 'Generic',
    unit: a.unit === 'Mtrs' ? 'Mtrs' : 'Nos',
    sale_price: a.sale_price === null ? '' : String(a.sale_price),
    rental_price: a.rental_price === null ? '' : String(a.rental_price),
    hsn_code: a.hsn_code ?? '',
    sac_code: a.sac_code ?? '',
    inclusion_label: a.inclusion_label ?? '',
    description: a.description ?? '',
  }
}

export function AccessoryFormPage() {
  const { id } = useParams()
  const existing = useAsync(() => (id ? accessoriesApi.get(id) : Promise.resolve(null)), [id])
  if (id && !existing.data) return existing.error ? <ErrorBanner error={existing.error} /> : <Loading />
  return <AccessoryForm key={id ?? 'new'} id={id} accessory={existing.data} />
}

function AccessoryForm({ id, accessory }: { id: string | undefined; accessory: Product | null }) {
  const navigate = useNavigate()
  const [form, setForm] = useState<FormState>(accessory ? toForm(accessory) : EMPTY)
  const [errors, setErrors] = useState<Partial<Record<keyof FormState, string>>>({})
  const history = useAsync(() => (id ? accessoriesApi.history(id) : Promise.resolve([])), [id])
  const save = useAction()

  const set = (key: keyof FormState) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value })

  const validate = () => {
    const next: typeof errors = {}
    if (!form.code.trim()) next.code = 'Required'
    else if (!/^[A-Za-z0-9][A-Za-z0-9 ._/-]*$/.test(form.code.trim())) next.code = 'Letters, digits, space . _ / - only'
    if (!form.name.trim()) next.name = 'Required'
    if (!form.accessory_type) next.accessory_type = 'Required'
    if (!form.brand.trim()) next.brand = 'Required'
    for (const key of ['sale_price', 'rental_price'] as const) {
      const v = price(form[key])
      if (v !== null && (Number.isNaN(v) || v < 0)) next[key] = 'Enter a number of 0 or more, or leave blank'
    }
    setErrors(next)
    return Object.keys(next).length === 0
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!validate()) return
    const body: AccessoryInput = {
      code: form.code.trim(),
      name: form.name.trim(),
      accessory_type: form.accessory_type as AccessoryType,
      brand: form.brand.trim(),
      unit: form.unit,
      sale_price: price(form.sale_price),
      rental_price: price(form.rental_price),
      hsn_code: text(form.hsn_code),
      sac_code: text(form.sac_code),
      inclusion_label: text(form.inclusion_label),
      description: text(form.description),
    }
    const saved = await save.run(() => {
      if (!id) return accessoriesApi.create(body)
      const { code: _code, ...changes } = body
      void _code
      return accessoriesApi.update(id, changes)
    })
    if (saved) navigate('/accessories')
  }

  return (
    <>
      <PageHeader
        title={accessory ? `Edit ${accessory.name}` : 'Add accessory'}
        subtitle={accessory ? `Code ${accessory.product_code}${accessory.active ? '' : ' · Inactive'}` : undefined}
      />
      <ErrorBanner error={save.error} className="mb-4" />
      <form onSubmit={submit} className="space-y-6">
        <Card title="Accessory">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Code" required error={errors.code} hint={id ? 'The code is the Excel import key and cannot change.' : undefined}>
              <Input value={form.code} onChange={set('code')} maxLength={60} disabled={!!id} />
            </Field>
            <Field label="Type" required error={errors.accessory_type}>
              <Select value={form.accessory_type} onChange={set('accessory_type')} placeholder="Select…" options={ACCESSORY_TYPES} />
            </Field>
            <Field label="Name" required error={errors.name} className="sm:col-span-2">
              <Input value={form.name} onChange={set('name')} maxLength={255} />
            </Field>
            <Field
              label='"Along with" label'
              hint='Short name printed on the radio line, e.g. "Li-on Battery". Blank uses the slot label.'
            >
              <Input value={form.inclusion_label} onChange={set('inclusion_label')} maxLength={100} />
            </Field>
            <Field label="Brand" required error={errors.brand}>
              <Input value={form.brand} onChange={set('brand')} maxLength={100} />
            </Field>
            <Field label="Unit">
              <Select value={form.unit} onChange={set('unit')} options={ACCESSORY_UNITS} />
            </Field>
            <div className="grid grid-cols-2 gap-4">
              <Field label="HSN code" hint="Goods.">
                <Input value={form.hsn_code} onChange={set('hsn_code')} maxLength={20} />
              </Field>
              <Field label="SAC code" hint="Services, e.g. installation.">
                <Input value={form.sac_code} onChange={set('sac_code')} maxLength={20} />
              </Field>
            </div>
            <Field label="Description" className="sm:col-span-2">
              <Textarea value={form.description} onChange={set('description')} />
            </Field>
          </div>
        </Card>
        <Card title="Prices">
          <div className="grid gap-4 sm:grid-cols-3">
            <Field
              label={`Sale price (₹${form.unit === 'Mtrs' ? ' per metre' : ''})`}
              error={errors.sale_price}
              hint="Leave blank if not known yet (shown as Price missing)."
            >
              <Input type="number" min={0} step="0.01" value={form.sale_price} onChange={set('sale_price')} />
            </Field>
            <Field label="Rental price (₹)" error={errors.rental_price} hint="Only if it is rented out.">
              <Input type="number" min={0} step="0.01" value={form.rental_price} onChange={set('rental_price')} />
            </Field>
          </div>
        </Card>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => navigate('/accessories')}>
            Cancel
          </Button>
          <Button type="submit" loading={save.pending}>
            {id ? 'Save changes' : 'Add accessory'}
          </Button>
        </div>
      </form>
      {id && <ChangeLog entries={history.data} />}
    </>
  )
}
