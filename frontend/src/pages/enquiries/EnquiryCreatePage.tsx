import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { ENQUIRY_CATEGORIES, ENQUIRY_TYPES, type EnquiryCategory, type EnquiryType } from '../../api/constants'
import { enquiriesApi } from '../../api/enquiries'
import type { EnquiryCreate } from '../../api/types'
import { Button, Card, ErrorBanner, Field, Input, PageHeader, Select, Textarea } from '../../components/ui'
import { COUNTRY_CODES, DEFAULT_COUNTRY_CODE, contactErrors, mobileDigits } from '../../lib/contact'
import { notifyEnquiriesChanged } from '../../lib/events'
import { hasErrors } from '../../lib/validate'
import { useAction } from '../../lib/useAsync'

// DD-016: "Company name" is customer_name (printed after M/s.). The old company field is
// now the Site name. The contact person prints as "Kind Attn. / Ref.:" with the designation.
const EMPTY = {
  customer_name: '',
  contact_person: '',
  contact_designation: '',
  phone_country_code: DEFAULT_COUNTRY_CODE,
  phone: '',
  landline_number: '',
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
  const [otherCode, setOtherCode] = useState(false)
  const [checked, setChecked] = useState(false)
  const { pending, error, run } = useAction()
  const set = (key: keyof typeof EMPTY) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }))
  const errors = checked ? contactErrors(form) : {}

  function pickCode(e: { target: { value: string } }) {
    const other = e.target.value === 'other'
    setOtherCode(other)
    setForm((f) => ({ ...f, phone_country_code: other ? '+' : e.target.value }))
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setChecked(true)
    if (hasErrors(contactErrors(form))) return
    // Send optional fields only when filled, so blank strings never hit EmailStr etc.
    const body = Object.fromEntries(
      Object.entries({ ...form, phone: mobileDigits(form.phone) })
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
            <Field label="Company name" required hint="Printed after M/s. on the quotation.">
              <Input value={form.customer_name} onChange={set('customer_name')} required />
            </Field>
            <Field label="Site name">
              <Input value={form.site_name} onChange={set('site_name')} />
            </Field>
            <Field label="Contact person" hint="Printed as Kind Attn. / Ref.">
              <Input value={form.contact_person} onChange={set('contact_person')} />
            </Field>
            <Field label="Designation">
              <Input value={form.contact_designation} onChange={set('contact_designation')} maxLength={160} />
            </Field>
            {/* DD-017 (BUG-02): country code and number are two labelled inputs on their own row,
                side by side from the sm breakpoint and stacked on a phone; 10 digits always fit. */}
            <div className="flex flex-col gap-4 sm:flex-row sm:items-start md:col-span-2">
              <Field label="Country code" error={errors.phone_country_code} className="shrink-0 sm:w-52">
                <div className="flex gap-2">
                  <Select
                    className="min-w-0 flex-1"
                    value={otherCode ? 'other' : form.phone_country_code}
                    onChange={pickCode}
                    options={[...COUNTRY_CODES, { value: 'other', label: 'Other' }]}
                  />
                  {otherCode && (
                    <Input
                      aria-label="Other country code"
                      className="w-20 shrink-0"
                      value={form.phone_country_code}
                      onChange={set('phone_country_code')}
                      placeholder="+880"
                    />
                  )}
                </div>
              </Field>
              <Field
                label="Mobile number"
                error={errors.phone}
                hint="Mobile or landline: at least one is required."
                className="min-w-0 flex-1"
              >
                <Input
                  type="tel"
                  inputMode="numeric"
                  autoComplete="tel-national"
                  maxLength={20}
                  className="min-w-[14ch] tabular-nums"
                  value={form.phone}
                  onChange={set('phone')}
                  placeholder={form.phone_country_code === '+91' ? '10 digits, e.g. 98200 00000' : 'Number without the country code'}
                />
              </Field>
            </div>
            <Field label="Landline" error={errors.landline_number}>
              <Input type="tel" value={form.landline_number} onChange={set('landline_number')} placeholder="022 2345 6789" />
            </Field>
            <Field label="Email" required error={errors.email}>
              <Input type="email" value={form.email} onChange={set('email')} required />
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
