"""PDF rendering adapter. Keeps the supplied quotation HTML/CSS unchanged."""
from io import BytesIO
from contextvars import ContextVar
from decimal import Decimal
from datetime import date, datetime
from sqlalchemy import text
from fastapi import HTTPException
from pathlib import Path

from app.modules.quotations.service import get_quotation as _get_quote, resolved_sender
from app.modules.quotations.letter import clean_requirement, printed_paragraphs
from app.modules.quotations import letter as letter_helpers
from app.modules.quotations import scope as scope_of_work
from app.modules.quotations import parts as quotation_parts
from app.modules.quotation_terms import engine as terms_engine
import html
from markupsafe import Markup
from app.db.session import SessionLocal

# DD-016 rule 8: while set, the renderer prints only this part (0-based position) as its
# own quotation. A ContextVar, so concurrent requests never see each other's choice.
_ONLY_PART = ContextVar('quotation_pdf_only_part', default=None)

# Header money fields a single-part PDF takes from its part.
_PART_MONEY = ('subtotal', 'freight', 'security_deposit', 'taxable_amount', 'tax_amount',
               'total_basic_amount', 'total_amount', 'tax_percent')


def only_part(q, index):
    """DD-016 rule 8: the quotation narrowed to one part, printed as its own quotation: its
    items, money, sale type and terms. The header scope is emptied so only the part's own
    Scope of Work prints, and the single-part letter intro is used."""
    part = (q.get('parts') or [])[index]
    narrowed = {**q, 'parts': [part], 'items': list(part.get('items') or []),
                'category': part.get('category') or q.get('category'),
                'terms': list(part.get('terms') or []), 'scope_clauses': [], 'scope_subtitle': None}
    narrowed.update({k: part.get(k) for k in _PART_MONEY if k in part})
    return narrowed


# Compatible helpers expected by the preserved original PDF renderer.
def get_quotation(quotation_id):
    db=SessionLocal()
    try:
        q=_get_quote(db,quotation_id)
        if _ONLY_PART.get() is not None:
            q=only_part(q, _ONLY_PART.get())
        enq=db.execute(text('SELECT * FROM sales_enquiries WHERE enquiry_id=:id'), {'id':str(q['enquiry_id'])}).mappings().first()
        enq=dict(enq or {})
        q.update({
          'customer_company':enq.get('company_name') or '', 'customer_name':enq.get('customer_name') or '',
          'customer_address':enq.get('address') or '', 'contact_person':enq.get('contact_person') or '',
          # DD-016: printed as "Kind Attn. / Ref.: <contact person>, <designation>".
          'contact_designation':enq.get('contact_designation') or '',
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
          # 6d: with several parts only the part list's lead-in prints, not "We have pleasure …".
          'body_paragraphs': printed_paragraphs(q.get('body_text'), len(q.get('parts') or []) > 1),
        })
        # DD-014 / Phase 6a: closing block signature (snapshot). Older quotations without
        # one fall back to the enquiry owner, then to the user who created the quotation.
        q.update({k: v or '' for k, v in resolved_sender(db, q, enq).items()})
        q['parts'] = prepare_parts(q)
        return q
    finally: db.close()


# ---------------------------------------------------------------------------
# DD-014: the template context of each part, formatted as in the 10-10-2026 formats.
# The money / items / terms helpers (format_money, _prepare_items, …) come from the
# preserved renderer, which is exec'd into this module's namespace below.
# ---------------------------------------------------------------------------

def quantity_display(quantity, unit):
    """'01 No.', '02 Nos.', '300 Mtrs.', '2.5 Mtrs.' : zero-padded, unit singular for 1."""
    try:
        qty = Decimal(str(quantity or 0))
    except Exception:
        return f'{quantity} {unit or ""}'.strip()
    number = f'{int(qty):02d}' if qty == qty.to_integral_value() else format(qty.normalize(), 'f')
    unit = str(unit or '').strip().rstrip('.')
    if not unit:
        return number
    if qty == 1 and len(unit) > 1 and unit.lower().endswith('s'):
        unit = unit[:-1]
    return f'{number} {unit}.'


def item_codes(item):
    """HSN (goods) and SAC (services) lines printed under the description."""
    codes = []
    if item.get('hsn_code'):
        codes.append(f"HSN Code: {item['hsn_code']}")
    if item.get('sac_code'):
        codes.append(f"SAC Code: {item['sac_code']}")
    return codes


def remark_spans(items):
    """Rowspan of the Remark cell per line: consecutive lines with the same remark share
    one merged cell (n on the first line, 0 on the others). A line without a remark gets
    its own empty cell (1)."""
    spans = [1] * len(items)
    n = 0
    while n < len(items):
        remark = (items[n].get('remark') or '').strip()
        end = n + 1
        if remark:
            while end < len(items) and (items[end].get('remark') or '').strip() == remark:
                spans[end] = 0
                end += 1
            spans[n] = end - n
        n = end
    return spans


def part_tax_rows(tax_type, tax_percent, tax_amount):
    """GST rows of one part: CGST + SGST (half each, rounding paise on SGST) or IGST."""
    amount = _money(tax_amount)
    percent = _decimal(tax_percent)
    kind = str(tax_type or 'GST').lower().replace(' ', '')
    if kind in ('gst', 'cgst/sgst') or ('cgst' in kind and 'sgst' in kind):
        half = _money(amount / Decimal('2'))
        return [{'label': f'CGST@{format_percent(percent / 2)}%', 'amount': format_money(half)},
                {'label': f'SGST@{format_percent(percent / 2)}%', 'amount': format_money(amount - half)}]
    if 'igst' in kind:
        return [{'label': f'IGST@{format_percent(percent)}%', 'amount': format_money(amount)}]
    return [{'label': f'{tax_type}@{format_percent(percent)}%', 'amount': format_money(amount)}]


def prepare_parts(q):
    """The parts of a fetched quotation (service.get_quotation) ready for the template."""
    out = []
    for n, part in enumerate(q.get('parts') or [], 1):
        raw = list(part.get('items') or [])
        # DD-015 (6c): "<description>, along with Li-on Battery, ..." from the line's snapshot.
        items = _prepare_items([{**i, 'description': quotation_parts.described(i)} for i in raw])
        for item, source in zip(items, raw):
            if source.get('rate') in (None, ''):
                # A blank rate (Draft only) prints empty cells, never 0.00.
                item['rate'] = ''
                item['line_total'] = ''
        spans = remark_spans(items)
        for item, span in zip(items, spans):
            item['qty_display'] = quantity_display(item.get('quantity'), item.get('unit'))
            item['codes'] = item_codes(item)
            item['locations_list'] = list(item.get('locations') or [])
            item['remark_rowspan'] = span
        category = part.get('category') or ''
        scope_clauses, scope_subtitle = ([], '')
        if part.get('scope_clauses'):
            scope_clauses, scope_subtitle = _prepare_scope(
                {**q, 'scope_clauses': part['scope_clauses'], 'scope_subtitle': part.get('scope_subtitle')}, category)
        out.append({
            'letter': part.get('letter') or quotation_parts.letter(n),
            'title': part.get('title') or '',
            'summary': part.get('title') or f'{category} offer',
            'category': category,
            'groups': [{'items': items}],
            'has_remark': any((i.get('remark') or '').strip() for i in items),
            'show_tax': part.get('show_tax', True) is not False,
            'note': part.get('note') or '',
            'subtotal': format_money(part.get('subtotal')),
            'freight': format_money(part.get('freight')),
            'security_deposit': format_money(part.get('security_deposit')),
            'taxable_amount': format_money(part.get('taxable_amount')),
            'tax_amount': format_money(part.get('tax_amount')),
            'total_basic_amount': format_money(part.get('total_basic_amount')),
            'total': format_money(part.get('total_amount')),
            'tax_percent': part.get('tax_percent'),
            'tax_rows': part_tax_rows(q.get('tax_type'), part.get('tax_percent'), part.get('tax_amount')),
            # DD-011: the part's saved terms (never the live master): master, then Payment, Billing.
            'terms': list(part.get('terms') or []),
            'terms_html': Markup(part_terms_html(list(part.get('terms') or []), category)),
            'terms_heading': 'Terms & Conditions:',
            'scope_clauses': scope_clauses,
            'scope_subtitle': scope_subtitle,
        })
    return out

def part_terms_html(terms, category):
    """DD-011: a part's saved terms as the numbered list. The preserved renderer prints the
    master clauses, then Payment, then Billing. 6d: an Outright Sale part prints its
    Payment line last, as in the 10-10-2026 formats' order chosen by the owner."""
    if not terms_engine.payment_last(category):
        return _render_master_terms_snapshot(terms)
    payment = [t for t in terms if terms_engine.is_payment_line(t)]
    rest = _render_master_terms_snapshot([t for t in terms if not terms_engine.is_payment_line(t)])
    if not payment:
        return rest
    tail = ''.join(f'<li>{html.escape(str(t).strip())}</li>' for t in payment)
    return rest[:-len('</ol>')] + tail + '</ol>' if rest else f'<ol>{tail}</ol>'


def _prepare_scope(payload, category):
    """DD-013: the saved scope snapshot, never the code defaults. Clause text is escaped
    (the template prints it with |safe), then the customer and "The User" are bolded in
    the first clause, as in the old renderer. The damage table rows print as stored."""
    clauses=scope_of_work.normalize_clauses(payload.get('scope_clauses'))
    customer=str(payload.get('company_name') or payload.get('customer_company') or payload.get('customer_name') or '').strip()
    rendered=[]
    for index, clause in enumerate(clauses):
        body=html.escape(clause['text'], quote=False)
        if index==0:
            if customer:
                quoted=f'“{html.escape(customer, quote=False)}”'
                body=body.replace(quoted, f'<strong>{quoted}</strong>', 1)
            body=body.replace('“The User”', '<strong>“The User”</strong>', 1)
        rendered.append({**clause, 'text': Markup(body)})
    subtitle=payload.get('scope_subtitle') or (scope_of_work.scope_subtitle(category) if rendered else '')
    return rendered, subtitle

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


def generate_part_pdfs(quotation_id, quote):
    """DD-016 rule 8: one PDF per part of `quote` (service.get_quotation), each printed as its
    own quotation, as [(filename, bytes)] in part order."""
    out = []
    for index, part in enumerate(quote.get('parts') or []):
        token = _ONLY_PART.set(index)
        try:
            data = generate_quotation_pdf(quotation_id).getvalue()
        finally:
            _ONLY_PART.reset(token)
        part_letter = part.get('letter') or quotation_parts.letter(index + 1)
        out.append((letter_helpers.part_attachment_name(quote.get('quotation_number'), part_letter,
                                                         part.get('category')), data))
    return out
