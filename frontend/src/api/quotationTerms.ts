// Quotation terms (DD-011). Master clauses and option management are Admin only;
// the quotation roles read active options and preview generated terms.
import { apiFetch } from './client'
import type { QuotationCategory, TermType } from './constants'
import type {
  GeneratedTerm,
  MasterTerm,
  MasterTermInput,
  SubjectTemplate,
  SubjectTemplateInput,
  TermOption,
  TermOptionInput,
} from './types'

export const quotationTermsApi = {
  listMaster: () => apiFetch<MasterTerm[]>('/quotation-terms/master'),
  createMaster: (body: MasterTermInput) => apiFetch<MasterTerm>('/quotation-terms/master', { method: 'POST', body }),
  updateMaster: (id: string, body: MasterTermInput) =>
    apiFetch<MasterTerm>(`/quotation-terms/master/${id}`, { method: 'PUT', body }),
  setMasterActive: (id: string, active: boolean) =>
    apiFetch<MasterTerm>(`/quotation-terms/master/${id}/${active ? 'activate' : 'deactivate'}`, { method: 'POST' }),

  /** Active options for the quotation form. Admin may pass activeOnly=false to see all. */
  options: (termType?: TermType, activeOnly = true) =>
    apiFetch<TermOption[]>('/quotation-terms/options', { query: { term_type: termType, active_only: activeOnly } }),
  createOption: (body: TermOptionInput) => apiFetch<TermOption>('/quotation-terms/options', { method: 'POST', body }),
  updateOption: (id: string, body: TermOptionInput) =>
    apiFetch<TermOption>(`/quotation-terms/options/${id}`, { method: 'PUT', body }),
  setOptionActive: (id: string, active: boolean) =>
    apiFetch<TermOption>(`/quotation-terms/options/${id}/${active ? 'activate' : 'deactivate'}`, { method: 'POST' }),

  /** DD-016: subject templates. The quotation roles read the active ones; Admin manages them. */
  subjectTemplates: (activeOnly = true) =>
    apiFetch<SubjectTemplate[]>('/quotation-terms/subject-templates', { query: { active_only: activeOnly } }),
  createSubjectTemplate: (body: SubjectTemplateInput) =>
    apiFetch<SubjectTemplate>('/quotation-terms/subject-templates', { method: 'POST', body }),
  updateSubjectTemplate: (id: string, body: SubjectTemplateInput) =>
    apiFetch<SubjectTemplate>(`/quotation-terms/subject-templates/${id}`, { method: 'PUT', body }),
  setSubjectTemplateActive: (id: string, active: boolean) =>
    apiFetch<SubjectTemplate>(`/quotation-terms/subject-templates/${id}/${active ? 'activate' : 'deactivate'}`, {
      method: 'POST',
    }),

  /** 6d: validity clauses show validityDays; an Outright Sale part ends with Payment (default Advance). */
  preview: (category: QuotationCategory, paymentTerms?: string, billingTerms?: string, validityDays?: number) =>
    apiFetch<GeneratedTerm[]>('/quotation-terms/preview', {
      method: 'POST',
      body: {
        category,
        payment_terms: paymentTerms || null,
        billing_terms: billingTerms || null,
        validity_days: validityDays && validityDays > 0 ? validityDays : null,
      },
    }),
}
