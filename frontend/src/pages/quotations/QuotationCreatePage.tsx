import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ApiError } from '../../api/client'
import type { QuotationCategory } from '../../api/constants'
import { enquiriesApi } from '../../api/enquiries'
import { quotationsApi } from '../../api/quotations'
import { ErrorBanner, Loading, PageHeader } from '../../components/ui'
import { useAction, useAsync } from '../../lib/useAsync'
import { EMPTY_QUOTATION, itemsPayload, lines, type QuotationFormValues } from '../../lib/quotationForm'
import { QuotationForm } from './QuotationForm'

/** Quotation builder. Quotation categories share values with enquiry categories. */
export function QuotationCreatePage() {
  const [params] = useSearchParams()
  const enquiryId = params.get('enquiry') ?? ''
  const navigate = useNavigate()
  const enquiry = useAsync(() => enquiriesApi.get(enquiryId), [enquiryId])
  const { pending, error, run } = useAction()
  const e = enquiry.data

  async function save(v: QuotationFormValues) {
    if (!v.category) return
    const category = v.category
    const created = await run(() =>
      quotationsApi.create({
        enquiry_id: enquiryId,
        category,
        subject: v.subject.trim(),
        requirement: e?.requirement,
        validity_days: Number(v.validity),
        tax_percent: Number(v.taxPercent),
        tax_type: v.taxType,
        freight: Number(v.freight || 0),
        security_deposit: Number(v.deposit || 0),
        terms: lines(v.terms),
        payment_terms: v.paymentTerms || null,
        billing_terms: v.billingTerms || null,
        scope_clauses: lines(v.scope),
        attendees: v.attendees,
        body_text: v.bodyText.trim() || null,
        items: itemsPayload(v.items),
      }),
    )
    if (created) navigate(`/quotations/${created.quotation_id}`, { replace: true })
  }

  if (!enquiryId) return <ErrorBanner error={new ApiError(0, 'Open a new quotation from an enquiry page.')} />
  if (enquiry.loading && !e) return <Loading />
  if (enquiry.error) return <ErrorBanner error={enquiry.error} />

  return (
    <>
      <PageHeader
        title="New quotation"
        subtitle={
          <>
            For{' '}
            <Link to={`/enquiries/${enquiryId}`} className="text-indigo-600 hover:underline">
              {e?.enquiry_number}
            </Link>{' '}
            · {e?.customer_name}
          </>
        }
      />
      <QuotationForm
        enquiryId={enquiryId}
        requirement={e?.requirement}
        initial={{ ...EMPTY_QUOTATION, category: (e?.enquiry_category as QuotationCategory | undefined) ?? '' }}
        submitLabel="Save draft"
        pending={pending}
        error={error}
        onSubmit={save}
        onCancel={() => navigate(-1)}
      />
    </>
  )
}
