import base64
import html
import json
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from io import BytesIO
from pathlib import Path

from fastapi import HTTPException
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup
from playwright.sync_api import sync_playwright

from app.services.quotation_service import (
    get_quotation,
    _prepare_scope,
    build_offer_wording,
)


APP_DIR = Path(__file__).resolve().parents[1]
TEMPLATE_DIR = APP_DIR / "templates"
CSS_FILE = TEMPLATE_DIR / "quotation.css"

LETTERHEAD_IMAGES = ("airtech-logo.png", "airtech-footer.png")
MONEY_QUANTUM = Decimal("0.01")

templates = Environment(
    loader=FileSystemLoader(str(TEMPLATE_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
)


def _decimal(value) -> Decimal:
    """Convert a stored monetary value to Decimal safely."""
    try:
        result = Decimal(str(value or 0))
        return result if result.is_finite() else Decimal("0")
    except (InvalidOperation, TypeError, ValueError):
        return Decimal("0")


def _money(value) -> Decimal:
    """Round a monetary amount to two decimal places."""
    return _decimal(value).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def format_money(value) -> str:
    """Format an amount in the Indian system: 187200 -> '1,87,200.00' (Phase 6a)."""
    amount = _money(value)
    sign = "-" if amount < 0 else ""
    whole, paise = f"{abs(amount):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups) + "," + tail
    return f"{sign}{whole}.{paise}"


def format_duration(value) -> str:
    """Display whole-number durations without an unnecessary decimal."""
    try:
        duration = Decimal(str(value))
        if not duration.is_finite():
            return str(value)
        if duration == duration.to_integral_value():
            return str(int(duration))
        return format(duration.normalize(), "f")
    except (InvalidOperation, TypeError, ValueError):
        return str(value)


def format_percent(value) -> str:
    """9.00 -> '9', 2.5 -> '2.5' (used in the GST row labels, e.g. GST@18%)."""
    try:
        pct = Decimal(str(value))
        if not pct.is_finite():
            return str(value)
        text = format(pct.normalize(), "f")
        return text
    except (InvalidOperation, TypeError, ValueError):
        return str(value)


def format_date(value) -> str:
    """Show dates as dd/mm/yyyy, like the company quotation (23/11/2026)."""
    text = str(value or "").strip()
    try:
        return datetime.fromisoformat(text[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return text


def embed_images(html: str) -> str:
    """Inline the letterhead images so Chromium never needs file paths."""
    for name in LETTERHEAD_IMAGES:
        path = TEMPLATE_DIR / name
        if path.exists():
            data = base64.b64encode(path.read_bytes()).decode("ascii")
            html = html.replace(
                f'src="{name}"',
                f'src="data:image/png;base64,{data}"',
            )
    return html


def _prepare_items(raw_items: list[dict]) -> list[dict]:
    """Prepare every saved quotation line for the PDF template."""
    prepared = []

    for item in raw_items:
        quantity = item.get("quantity", 0)
        rate = item.get("rate", 0)
        duration = item.get("duration", 1)

        line_total = item.get("line_total")
        if line_total in (None, ""):
            line_total = _money(_decimal(quantity) * _decimal(rate) * _decimal(duration))

        prepared.append({
            **item,
            "quantity": quantity,
            "unit": item.get("unit") or "Nos",
            "rate": format_money(rate),
            "rate_unit": item.get("rate_unit") or "",
            "duration": duration,
            "duration_display": format_duration(duration),
            "line_total": format_money(line_total),
        })

    return prepared



def _inject_commercial_terms_into_numbered_list(terms_html: str, payment_terms: str, billing_terms: str) -> str:
    """Replace legacy Billing/Payment clauses inside an ordered list with selected values."""
    if not terms_html:
        return terms_html

    replacements = {
        "billing": f"<strong>Billing:</strong> {billing_terms}." if billing_terms else "",
        "payment": f"<strong>Payment:</strong> {payment_terms}." if payment_terms else "",
    }

    # Replace existing numbered clauses, keeping them in their original positions.
    li_pattern = re.compile(r"<li\b[^>]*>.*?</li>", re.IGNORECASE | re.DOTALL)
    found = {"billing": False, "payment": False}

    def replace_li(match):
        content = match.group(0)
        lower = re.sub(r"<[^>]+>", " ", content).lower()
        if re.search(r"\bbilling\s*:", lower):
            found["billing"] = True
            return f"<li>{replacements['billing']}</li>" if replacements["billing"] else ""
        if re.search(r"\bpayment\s*:", lower):
            found["payment"] = True
            return f"<li>{replacements['payment']}</li>" if replacements["payment"] else ""
        return content

    updated = li_pattern.sub(replace_li, terms_html)

    # If the template had no corresponding clauses, append selected terms to the first ordered list.
    additions = []
    for key in ("billing", "payment"):
        if replacements[key] and not found[key]:
            additions.append(f"<li>{replacements[key]}</li>")
    if additions:
        ol_pattern = re.compile(r"<ol\b[^>]*>.*?</ol>", re.IGNORECASE | re.DOTALL)
        if ol_pattern.search(updated):
            updated = ol_pattern.sub(lambda m: m.group(0)[:-5] + "".join(additions) + "</ol>", updated, count=1)
        else:
            updated += "<ol>" + "".join(additions) + "</ol>"
    return updated


def _render_master_terms_snapshot(snapshot) -> str:
    """Render Master T&C first, followed by Payment and Billing clauses."""
    if snapshot in (None, "", []):
        return ""

    data = snapshot
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except (json.JSONDecodeError, TypeError):
            return ""

    if isinstance(data, dict):
        data = data.get("terms") or data.get("clauses") or data.get("items") or []
    if not isinstance(data, list):
        return ""

    master_clauses = []
    commercial = {"payment": [], "billing": []}

    for clause in data:
        if isinstance(clause, str):
            text = clause.strip()
            source = ""
        elif isinstance(clause, dict):
            text = str(
                clause.get("term_text")
                or clause.get("clause_text")
                or clause.get("text")
                or clause.get("content")
                or clause.get("wording")
                or clause.get("term")
                or ""
            ).strip()
            source = str(clause.get("source") or "").strip().lower()
        else:
            continue

        if not text:
            continue

        # Older snapshots may not have a source field, so also recognize labels.
        if source not in {"payment", "billing"}:
            if re.match(r"^payment\s*:", text, flags=re.IGNORECASE):
                source = "payment"
            elif re.match(r"^billing\s*:", text, flags=re.IGNORECASE):
                source = "billing"

        if source in commercial:
            label = "Payment" if source == "payment" else "Billing"
            if not re.match(rf"^{label}\s*:", text, flags=re.IGNORECASE):
                text = f"{label}: {text.rstrip(' .;:')} .".replace(" .", ".")
            commercial[source].append(text)
        else:
            master_clauses.append(text)

    # Always keep the Master T&C clauses together, then Payment, then Billing.
    ordered = master_clauses + commercial["payment"] + commercial["billing"]
    return "<ol>" + "".join(f"<li>{html.escape(text)}</li>" for text in ordered) + "</ol>" if ordered else ""

def generate_quotation_pdf(quotation_id: str) -> BytesIO:
    """Render a saved quotation using the editable HTML/CSS template."""
    quotation = get_quotation(quotation_id)

    raw_items = quotation.get("items") or []
    quotation_category = str(quotation.get("category") or "Outright Sale")

    # Rebuild the rental damage-charge rows from the actual products in this
    # quotation. This also refreshes older saved quotations whose scope snapshot
    # contains only the previous Handset-only damage table.
    if quotation_category == "Rental":
        scope_payload = {**quotation, "items": raw_items}
        scope_clauses, scope_subtitle = _prepare_scope(scope_payload, quotation_category)
        quotation["scope_clauses"] = scope_clauses
        quotation["scope_subtitle"] = scope_subtitle
    elif not quotation.get("scope_clauses"):
        scope_payload = {**quotation, "items": raw_items}
        scope_clauses, scope_subtitle = _prepare_scope(scope_payload, quotation_category)
        quotation["scope_clauses"] = scope_clauses
        quotation["scope_subtitle"] = scope_subtitle

    items = _prepare_items(raw_items)

    # Read the saved commercial values. The service calculates GST on
    # product subtotal plus freight for Outright Sale quotations.
    subtotal_value = _money(quotation.get("subtotal"))
    freight_value = _money(quotation.get("freight"))
    taxable_value = quotation.get("taxable_amount")
    if taxable_value in (None, ""):
        taxable_value = subtotal_value + freight_value
    taxable_value = _money(taxable_value)

    tax_amount_value = quotation.get("tax_amount")
    if tax_amount_value in (None, ""):
        tax_amount_value = (
            taxable_value * _decimal(quotation.get("tax_percent")) / Decimal("100")
        )
    tax_amount_value = _money(tax_amount_value)

    # Prepare customer-facing GST rows. For an intra-state
    # CGST/SGST quotation, split the saved total tax equally.
    # Assign any rounding paise to SGST so the displayed components
    # always add back to the saved tax amount.
    tax_type_value = str(quotation.get("tax_type") or "GST").strip()
    normalized_tax_type = tax_type_value.lower().replace(" ", "")
    tax_percent_value = _decimal(quotation.get("tax_percent"))

    if "cgst" in normalized_tax_type and "sgst" in normalized_tax_type:
        half_tax_amount = _money(tax_amount_value / Decimal("2"))
        sgst_amount = tax_amount_value - half_tax_amount
        half_tax_percent = tax_percent_value / Decimal("2")
        tax_rows = [
            {
                "label": f"CGST@{format_percent(half_tax_percent)}%",
                "amount": format_money(half_tax_amount),
            },
            {
                "label": f"SGST@{format_percent(half_tax_percent)}%",
                "amount": format_money(sgst_amount),
            },
        ]
    elif "igst" in normalized_tax_type:
        tax_rows = [{
            "label": f"IGST@{format_percent(tax_percent_value)}%",
            "amount": format_money(tax_amount_value),
        }]
    else:
        # Preserve existing behavior for other/legacy tax types.
        tax_rows = [{
            "label": f"{tax_type_value}@{format_percent(tax_percent_value)}%",
            "amount": format_money(tax_amount_value),
        }]

    security_deposit_value = _money(quotation.get("security_deposit"))
    total_basic_value = quotation.get("total_basic_amount")
    if total_basic_value in (None, ""):
        total_basic_value = subtotal_value + freight_value + security_deposit_value
    total_basic_value = _money(total_basic_value)

    total_value = quotation.get("total")
    if total_value in (None, ""):
        total_value = total_basic_value + tax_amount_value
    total_value = _money(total_value)

    # Use the saved snapshot, not the current reusable template.
    snapshot_content = quotation.get("terms_template_content_html") or ""
    template_id = quotation.get("terms_template_id") or ""
    include_template_terms = quotation.get(
        "terms_template_include_in_pdf",
        False,
    )

    if isinstance(include_template_terms, str):
        include_template_terms = (
            include_template_terms.strip().lower()
            in {"true", "1", "yes"}
        )

    if template_id:
        terms_html = snapshot_content if include_template_terms else ""
    else:
        # Backward compatibility for quotations created before templates.
        terms_html = quotation.get("terms") or ""

    payment_terms_value = str(quotation.get("payment_terms") or "").strip()
    billing_terms_value = str(quotation.get("billing_terms") or "").strip()

    # New quotations use the immutable generated Master T&C snapshot.
    # Older quotations without a snapshot retain the existing template behavior.
    master_snapshot_html = _render_master_terms_snapshot(
        quotation.get("master_terms_snapshot")
    )
    if master_snapshot_html:
        terms_html = master_snapshot_html
    else:
        # Backward compatibility for quotations created before Master T&C snapshots.
        terms_html = _inject_commercial_terms_into_numbered_list(
            terms_html, payment_terms_value, billing_terms_value
        )

    # Saved (possibly user-edited) subject wins; older quotations get the default.
    subject_text, requirement_text = build_offer_wording(quotation)

    context = {
        **quotation,
        "company_address": (
            "C-509, Groma House, Plot No. 14C, Sector-19, "
            "Vashi, Navi Mumbai - 400703"
        ),
        "company_contact": "",
        "subject": subject_text,
        "requirement_text": requirement_text,
        "introduction": "Greetings from Airtech Solutions.",
        "offer_title": (
            f"Offer for {quotation.get('category') or 'products and services'}"
        ),
        "customer_company": quotation.get("customer_company") or "",
        "customer_name": quotation.get("customer_name") or "",
        "customer_address": quotation.get("customer_address") or "",
        "contact_person": quotation.get("contact_person") or "",
        "site_name": quotation.get("site_name") or "",
        "site_address": quotation.get("site_address") or "",
        "quotation_number": quotation.get("quotation_number") or "",
        # Stored numbering: original = 1, first revision = 2, ...
        # Printed numbering: original = no label, first revision = "Rev 1".
        "revision_number": max(0, int(quotation.get("revision_number") or 1) - 1),
        "revision_reason": quotation.get("revision_reason") or "",
        "payment_terms": payment_terms_value,
        "billing_terms": billing_terms_value,
        "delivery_terms": quotation.get("delivery_terms") or "",
        "quotation_date": format_date(quotation.get("quotation_date")),
        "validity_days": quotation.get("validity_days") or 30,
        "subtotal": format_money(subtotal_value),
        "discount": format_money(0),
        "freight": format_money(freight_value),
        "security_deposit": format_money(security_deposit_value),
        "total_basic_amount": format_money(total_basic_value),
        "scope_clauses": quotation.get("scope_clauses") or [],
        "scope_subtitle": quotation.get("scope_subtitle") or str(quotation.get("category") or "Outright Sale").upper(),
        "category": quotation.get("category") or "",
        "taxable_amount": format_money(taxable_value),
        "tax_amount": format_money(tax_amount_value),
        "tax_rows": tax_rows,
        "total": format_money(total_value),
        "tax_percent": quotation.get("tax_percent", 0),
        "tax_type": tax_type_value,
        "terms": Markup(terms_html),
        "items": items,
    }

    try:
        template = templates.get_template("quotation.html")
        html = template.render(**context)

        # Inline the stylesheet without changing the PDF layout.
        if CSS_FILE.exists():
            css = CSS_FILE.read_text(encoding="utf-8")
            style_tag = f"<style>\n{css}\n</style>"

            if "</head>" in html:
                html = html.replace(
                    "</head>",
                    f"{style_tag}\n</head>",
                    1,
                )
            else:
                html = f"{style_tag}\n{html}"

        # Inline the letterhead images.
        html = embed_images(html)

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page()
                page.set_content(html, wait_until="load")

                pdf_bytes = page.pdf(
                    format="A4",
                    print_background=True,
                    display_header_footer=False,
                    prefer_css_page_size=True,
                    margin={
                        "top": "0mm",
                        "right": "0mm",
                        "bottom": "0mm",
                        "left": "0mm",
                    },
                )
            finally:
                browser.close()

        return BytesIO(pdf_bytes)

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to generate quotation PDF: {exc}",
        ) from exc