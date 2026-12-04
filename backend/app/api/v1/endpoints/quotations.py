
from fastapi import APIRouter, Depends, HTTPException, Body
from fastapi.responses import Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import require_roles
from app.modules.auth.scoping import is_store, store_quotation_clause
from app.modules.quotations.schemas import (
    QuotationCreate,
    QuotationDraftUpdate,
    ApprovalDecision,
    ApprovalRuleCreate,
    BodyPreviewIn,
    ScopePreviewIn,
    OutlookDraftIn,
    CustomerResponse,
    EmailSentConfirmation,
    SentConfirmation,
    StatusChange,
)
from app.modules.quotations import letter, service

router = APIRouter(prefix='/quotations', tags=['Sales Quotations'])

READ_ROLES = ('Admin', 'Sales', 'Sales Manager', 'Order / Store', 'Store Team', 'Accounts', 'SDE')
WRITE_ROLES = ('Admin', 'Sales', 'Sales Manager', 'SDE')
APPROVER_ROLES = ('Admin', 'Sales Manager')


def _assert_quote_access(db, quotation_id, user):
    """Sales see their own enquiries' quotations. Store roles see only quotations an SOR
    refers to (DD-005). Hidden quotations return 404, not 403."""
    if user.get('role') == 'Sales':
        visible = db.execute(text("""SELECT 1 FROM quotations q JOIN sales_enquiries e USING (enquiry_id)
            WHERE q.quotation_id=:qid AND (e.created_by_user_id=:uid OR e.assigned_to_user_id=:uid)"""),
            {'qid': str(quotation_id), 'uid': str(user['user_id'])}).scalar_one_or_none()
    elif is_store(user):
        visible = db.execute(text("SELECT 1 FROM quotations WHERE quotation_id=:qid AND "
                                  + store_quotation_clause()),
                             {'qid': str(quotation_id)}).scalar_one_or_none()
    else:
        return
    if not visible:
        raise HTTPException(404, 'Quotation not found')


@router.post('/', status_code=201)
def create(
    payload: QuotationCreate,
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    return service.create_quotation(db, payload, user)


@router.post('/body-preview')
def body_preview(
    payload: BodyPreviewIn,
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    """DD-012: the generated letter body for an enquiry, attendees and requirement."""
    return service.body_preview(db, payload, user)


@router.post('/scope-preview')
def scope_preview(
    payload: ScopePreviewIn,
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    """DD-013: the default Scope of Work (rental clauses and filtered damage table) for the form."""
    return service.scope_preview(db, payload, user)


@router.get('/attendee-options')
def attendee_options(
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    """DD-012: active users (id and name only) for the "Our attendee(s)" picker."""
    return service.attendee_options(db)


@router.get('/part-note-presets')
def part_note_presets(
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    """DD-014: preset notes printed under a part, by sale type (Admin configuration key
    quotation.part_note_presets, else the built-in Airtalk airtime note for Rental)."""
    return service.part_note_presets(db)


@router.get('/form-defaults')
def form_defaults(
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    """DD-021: Admin-configured defaults for the quotation form (rental deposit: auto / none)."""
    return service.form_defaults(db)


@router.get('/approval-rules')
def list_approval_rules(db: Session = Depends(get_db), user: dict = Depends(require_roles('Admin'))):
    return service.list_approval_rules(db)


@router.post('/approval-rules', status_code=201)
def create_approval_rule(payload: ApprovalRuleCreate, db: Session = Depends(get_db), user: dict = Depends(require_roles('Admin'))):
    return service.save_approval_rule(db, payload, actor=user)


@router.put('/approval-rules/{rule_id}')
def update_approval_rule(rule_id: str, payload: ApprovalRuleCreate, db: Session = Depends(get_db), user: dict = Depends(require_roles('Admin'))):
    return service.save_approval_rule(db, payload, rule_id, user)


@router.delete('/approval-rules/{rule_id}')
def disable_approval_rule(rule_id: str, db: Session = Depends(get_db), user: dict = Depends(require_roles('Admin'))):
    result = service.disable_approval_rule(db, rule_id, user)
    if not result:
        raise HTTPException(404, 'Approval rule not found')
    return result


@router.get('/')
def list_quotes(
    enquiry_id: str | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*READ_ROLES)),
):
    return [service.present_quotation(db, q) for q in service.list_quotations(db, enquiry_id, status, user)]


@router.get('/{quotation_id}')
def get_quote(
    quotation_id: str,
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*READ_ROLES)),
):
    _assert_quote_access(db, quotation_id, user)
    return service.present_quotation(db, service.get_quotation(db, quotation_id))


@router.patch('/{quotation_id}')
def edit_draft(
    quotation_id: str,
    payload: QuotationDraftUpdate,
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    _assert_quote_access(db, quotation_id, user)
    return service.present_quotation(db, service.update_draft(db, quotation_id, payload, user))


@router.post('/{quotation_id}/sent')
def sent(
    quotation_id: str,
    payload: SentConfirmation,
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    _assert_quote_access(db, quotation_id, user)
    return service.present_quotation(db, service.confirm_sent(db, quotation_id, payload, user))


@router.get('/{quotation_id}/email-draft')
def email_draft(
    quotation_id: str,
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    """DD-012: defaults for the Send quotation form (To, Cc, Subject, Body)."""
    _assert_quote_access(db, quotation_id, user)
    return service.email_draft_defaults(db, service.get_quotation(db, quotation_id), user)


@router.post('/{quotation_id}/outlook-draft')
def outlook_draft(
    quotation_id: str,
    payload: OutlookDraftIn,
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    """DD-012: return an unsent .eml draft (PDF attached) for Outlook. DD-017: this is not a
    send. The quotation stays "Ready to send" and only a history row records the draft;
    "Mark as sent" (POST /mark-email-sent) records the real send. The PDFs are rendered
    before anything is written. DD-016 rule 8: pdf_mode "per_part" attaches one PDF per
    part (each printed as its own quotation) to the same email."""
    _assert_quote_access(db, quotation_id, user)
    q = service.get_quotation(db, quotation_id)
    service.assert_sendable(q)
    try:
        from app.modules.quotations.pdf_service import generate_part_pdfs, generate_quotation_pdf
        if payload.pdf_mode == 'per_part' and len(q.get('parts') or []) > 1:
            attachments = generate_part_pdfs(quotation_id, q)
        else:
            attachments = [(letter.attachment_name(q['quotation_number']),
                            generate_quotation_pdf(quotation_id).getvalue())]
    except ImportError as exc:
        raise HTTPException(503, detail=f'PDF dependencies are not installed: {exc}')
    to, cc = [str(a) for a in payload.to], [str(a) for a in payload.cc]
    service.record_outlook_draft(db, q, user, to, cc, payload.follow_up_at, payload.pdf_mode,
                                 [name for name, _ in attachments])
    eml =letter.build_eml(to, cc, payload.subject, letter.text_to_html(payload.body),
                           None, q['quotation_number'], text_body=payload.body, attachments=attachments)
    filename = letter.attachment_name(q['quotation_number'], 'eml')
    return Response(eml, media_type='message/rfc822',
                    headers={'Content-Disposition': f'attachment; filename="{filename}"',
                             'Access-Control-Expose-Headers': 'Content-Disposition'})


@router.post('/{quotation_id}/mark-email-sent')
def mark_email_sent(
    quotation_id: str,
    payload: EmailSentConfirmation = Body(default_factory=EmailSentConfirmation),
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    """DD-017: "Did you send the email to the customer?" Yes -> Sent, with the recipients,
    PDF mode and attachments of the latest Outlook draft. 409 when no draft is pending."""
    _assert_quote_access(db, quotation_id, user)
    return service.present_quotation(db, service.confirm_email_sent(db, quotation_id, payload, user))


@router.post('/{quotation_id}/status')
def status_change(
    quotation_id: str,
    payload: StatusChange,
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    _assert_quote_access(db, quotation_id, user)
    return service.present_quotation(db, service.change_status(db, quotation_id, payload, user))


@router.post('/{quotation_id}/customer-response')
def customer_response(
    quotation_id: str,
    payload: CustomerResponse,
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    """Won, Negotiation, Revision Requested or Lost (DD-009)."""
    _assert_quote_access(db, quotation_id, user)
    result = service.customer_response(db, quotation_id, payload, user)
    for key in ("quotation", "revision"):
        if isinstance(result.get(key), dict):
            result[key] = service.present_quotation(db, result[key])
    return result


@router.post('/{quotation_id}/approval')
def approval_decision(
    quotation_id: str,
    payload: ApprovalDecision,
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*APPROVER_ROLES)),
):
    _assert_quote_access(db, quotation_id, user)
    return service.present_quotation(db, service.decide_approval(db, quotation_id, payload, user))


@router.post('/{quotation_id}/revision')
def revision(
    quotation_id: str,
    revision_reason: str | None = Body(default=None),
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    _assert_quote_access(db, quotation_id, user)
    return service.present_quotation(db, service.create_revision(
        db,
        quotation_id,
        user,
        revision_reason,
    ))


@router.get('/{quotation_id}/history')
def history(
    quotation_id: str,
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*READ_ROLES)),
):
    _assert_quote_access(db, quotation_id, user)
    return service.history(db, quotation_id)


@router.get('/{quotation_id}/pdf')
def pdf(
    quotation_id: str,
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*READ_ROLES)),
):
    _assert_quote_access(db, quotation_id, user)
    try:
        from app.modules.quotations.pdf_service import generate_quotation_pdf

        data = generate_quotation_pdf(quotation_id)

        return Response(
            data.getvalue(),
            media_type='application/pdf',
            headers={
                'Content-Disposition': f'inline; filename="{quotation_id}.pdf"'
            },
        )

    except ImportError as exc:
        raise HTTPException(
            503,
            detail=f'PDF dependencies are not installed: {exc}',
        )
