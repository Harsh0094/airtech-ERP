"""PDF rendering adapter. Keeps the supplied quotation HTML/CSS unchanged."""
from io import BytesIO
from decimal import Decimal
from datetime import date, datetime
from sqlalchemy import text
from fastapi import HTTPException
from pathlib import Path

from app.modules.quotations.service import get_quotation as _get_quote
from app.modules.quotations.letter import clean_requirement, paragraphs
from app.db.session import SessionLocal

# Compatible helpers expected by the preserved original PDF renderer.
def get_quotation(quotation_id):
    db=SessionLocal()
    try:
        q=_get_quote(db,quotation_id)
        enq=db.execute(text('SELECT * FROM sales_enquiries WHERE enquiry_id=:id'), {'id':str(q['enquiry_id'])}).mappings().first()
        enq=dict(enq or {})
        q.update({
          'customer_company':enq.get('company_name') or '', 'customer_name':enq.get('customer_name') or '',
          'customer_address':enq.get('address') or '', 'contact_person':enq.get('contact_person') or '',
          'site_name':enq.get('site_name') or '', 'site_address':enq.get('site_address') or '',
          'quotation_date':q.get('created_at'), 'revision_number':q.get('revision') or 1,
          'offer_for':q.get('requirement') or '', 'payment_terms':q.get('payment_terms') or '',
          'billing_terms':q.get('billing_terms') or '', 'delivery_terms':'',
          # DD-011: the saved terms list (never the live master) prints as a numbered list.
          'master_terms_snapshot': list(q.get('terms') or []),
          'total_basic_amount':q.get('taxable_amount'), 'total':q.get('total_amount'),
          'terms': '\n'.join(q.get('terms') or []), 'tax_type':'CGST/SGST' if q.get('tax_type')=='GST' else q.get('tax_type'),
          # DD-012: the saved letter body replaces the fixed introduction. Older quotations
          # without one keep the template's default wording.
          'body_paragraphs': paragraphs(q.get('body_text')),
        })
        return q
    finally: db.close()

def _prepare_scope(payload, category):
    clauses=payload.get('scope_clauses') or []
    return clauses, payload.get('scope_subtitle') or category

def build_offer_wording(quotation):
    subject=str(quotation.get('subject') or 'Quotation for '+str(quotation.get('category') or 'products/services'))
    req=clean_requirement(str(quotation.get('requirement_text') or quotation.get('requirement') or ''))
    return subject,req

# The supplied renderer is retained in its original style/structure. The only
# changes are its service imports and local adapter helpers above.
from pathlib import Path
_original_file=Path(__file__).with_name('pdf_service_original.py')
_source=_original_file.read_text(encoding='utf-8')
_source=_source.replace('from app.services.quotation_service import (\n    get_quotation,\n    _prepare_scope,\n    build_offer_wording,\n)', '# Helpers above adapt the preserved renderer to the ERP quotation tables.')
_source=_source.replace('TEMPLATE_DIR = APP_DIR / \"templates\"', 'TEMPLATE_DIR = Path(__file__).resolve().parent / \"templates\"')
_source=_source.replace('CSS_FILE = TEMPLATE_DIR / \"quotation.css\"', 'CSS_FILE = TEMPLATE_DIR / \"quotation.css\"')
_namespace=globals()
exec(compile(_source, str(_original_file), 'exec'), _namespace)
