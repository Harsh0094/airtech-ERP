import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { ENQUIRY_CATEGORIES, ENQUIRY_TYPES, type EnquiryCategory, type EnquiryType } from '../../api/constants'
import { enquiriesApi } from '../../api/enquiries'
import type { EnquiryCreate } from '../../api/types'
import { Button, Card, ErrorBanner, Field, Input, PageHeader, Select, Textarea } from '../../components/ui'
import { notifyEnquiriesChanged } from '../../lib/events'
import { useAction } from '../../lib/useAsync'

const EMPTY = {
  customer_name: '',
  company_name: '',
  contact_person: '',
  phone: '',
  email: '',
  address: '',
  site_name: '',
  site_address: '',
  enquiry_type: '' as EnquiryType | '',
  enquiry_category: '' as EnquiryCategory | '',
  requirement: '',
  source: '',
  remarks: '',
}

export function EnquiryCreatePage() {
  const navigate = useNavigate()
  const [form, setForm] = useState(EMPTY)
  const { pending, error, run } = useAction()
  const set = (key: keyof typeof EMPTY) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }))

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    // Send optional fields only when filled, so blank strings never hit EmailStr etc.
    const body = Object.fromEntries(
      Object.entries(form)
        .map(([k, v]) => [k, v.trim()])
        .filter(([, v]) => v !== ''),
    ) as unknown as EnquiryCreate
    const created = await run(() => enquiriesApi.create(body))
    if (created) {
      notifyEnquiriesChanged()
      navigate(`/enquiries/${created.enquiry_id}`)
    }
  }

  return (
    <>
      <PageHeader title="New enquiry" subtitle="New enquiries start unassigned and land in the manager's queue." />
      <form onSubmit={onSubmit} className="space-y-6">
        <ErrorBanner error={error} />
        <Card title="Customer">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Field label="Customer name" required>
              <Input value={form.customer_name} onChange={set('customer_name')} required />
            </Field>
            <Field label="Company name">
              <Input value={form.company_name} onChange={set('company_name')} />
            </Field>
            <Field label="Contact person">
              <Input value={form.contact_person} onChange={set('contact_person')} />
            </Field>
            <Field label="Phone" required>
              <Input type="tel" value={form.phone} onChange={set('phone')} required />
            </Field>
            <Field label="Email">
              <Input type="email" value={form.email} onChange={set('email')} />
            </Field>
            <Field label="Source" hint="e.g. Website, Referral, Walk-in">
              <Input value={form.source} onChange={set('source')} />
            </Field>
            <Field
              label="Customer (billing) address"
              hint="Printed on the quotation as the customer's address."
              className="md:col-span-2"
            >
              <Textarea value={form.address} onChange={set('address')} rows={2} />
            </Field>
            <Field label="Site name">
              <Input value={form.site_name} onChange={set('site_name')} />
            </Field>
            <Field label="Site address" hint="Where the equipment is used or delivered, if different.">
              <Textarea value={form.site_address} onChange={set('site_address')} rows={2} />
            </Field>
          </div>
        </Card>
        <Card title="Requirement">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Field label="Enquiry type" required>
              <Select value={form.enquiry_type} onChange={set('enquiry_type')} options={ENQUIRY_TYPES} placeholder="Select…" required />
            </Field>
            <Field label="Enquiry category" required>
              <Select
                value={form.enquiry_category}
                onChange={set('enquiry_category')}
                options={ENQUIRY_CATEGORIES}
                placeholder="Select…"
                required
              />
            </Field>
            <Field label="Requirement" required className="md:col-span-2">
              <Textarea value={form.requirement} onChange={set('requirement')} required rows={4} />
            </Field>
            <Field label="Remarks" className="md:col-span-2">
              <Textarea value={form.remarks} onChange={set('remarks')} rows={2} />
            </Field>
          </div>
        </Card>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => navigate(-1)}>
            Cancel
          </Button>
          <Button type="submit" loading={pending}>
            Create enquiry
          </Button>
        </div>
      </form>
    </>
  )
}
