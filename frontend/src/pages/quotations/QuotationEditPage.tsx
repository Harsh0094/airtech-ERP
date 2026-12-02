import { Link, useNavigate, useParams } from 'react-router-dom'
import { quotationsApi } from '../../api/quotations'
import { ErrorBanner, Loading, Notice, PageHeader } from '../../components/ui'
import { useAction, useAsync } from '../../lib/useAsync'
import { isEditable } from '../../lib/quotation'
import { itemsPayload, lines, scopePayload, valuesFromQuotation, type QuotationFormValues } from '../../lib/quotationForm'
import { QuotationForm } from './QuotationForm'

/** F19: edit a Draft quotation, including a revision created after "Revision requested". */
export function QuotationEditPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const quote = useAsync(() => quotationsApi.get(id), [id])
  const { pending, error, run } = useAction()

  async function save(v: QuotationFormValues) {
    const saved = await run(() =>
      quotationsApi.update(id, {
        subject: v.subject.trim(),
        validity_days: Number(v.validity),
        tax_percent: Number(v.taxPercent),
        tax_type: v.taxType,
        freight: Number(v.freight || 0),
        security_deposit: Number(v.deposit || 0),
        terms: lines(v.terms),
        payment_terms: v.paymentTerms || null,
        billing_terms: v.billingTerms || null,
        scope_clauses: scopePayload(v.scope, v.scopeTable),
        attendees: v.attendees,
        body_text: v.bodyText.trim() || null,
        items: itemsPayload(v.items),
      }),
    )
    if (saved) navigate(`/quotations/${id}`, { replace: true })
  }

  if (quote.loading && !quote.data) return <Loading />
  if (!quote.data) return <ErrorBanner error={quote.error} />
  const q = quote.data

  return (
    <>
      <PageHeader
        title={`Edit ${q.quotation_number}`}
        subtitle={
          <>
            <Link to={`/quotations/${q.quotation_id}`} className="text-indigo-600 hover:underline">
              Back to quotation
            </Link>{' '}
            · {q.customer_name}
          </>
        }
      />
      {isEditable(q) ? (
        <>
          {q.revision_reason && (
            <div className="mb-4">
              <Notice>
                <span className="whitespace-pre-wrap">Revision reason: {q.revision_reason}</span>
              </Notice>
            </div>
          )}
          <QuotationForm
            enquiryId={q.enquiry_id}
            requirement={q.requirement}
            initial={valuesFromQuotation(q)}
            categoryLocked
            submitLabel="Save changes"
            pending={pending}
            error={error}
            onSubmit={save}
            onCancel={() => navigate(`/quotations/${q.quotation_id}`)}
          />
        </>
      ) : (
        <Notice tone="warning">
          Only a Draft quotation that is the latest revision can be edited. This one is {q.status}
          {q.is_latest_revision === false ? ' and has a newer revision' : ''}. To change a sent quotation, record the
          customer's response as "Revision requested".
        </Notice>
      )}
    </>
  )
}
