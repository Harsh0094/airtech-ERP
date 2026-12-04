"""DD-018: the quotation PDF follows the reference Rental format (docs/reference/formate,
git-ignored). Rendered with the reference content from tests/reference_rental.py."""
import re
from pathlib import Path

import pytest

from app.modules.quotations import pdf_service, scope
from tests.reference_rental import CUSTOMER, raw_quote
from tests.test_quotation_scope import _rendered_html

CSS = (Path(pdf_service.__file__).with_name("templates") / "quotation.css").read_text(encoding="utf-8")
ENQUIRY = {"company_name": CUSTOMER, "customer_name": CUSTOMER, "address": "Thane"}


def _reference(**header):
    q = {**raw_quote(), **header}
    q.update(pdf_service.print_fields(q, ENQUIRY))
    q["parts"] = pdf_service.prepare_parts(q)
    return q


@pytest.fixture
def html(monkeypatch):
    return _rendered_html(monkeypatch, _reference())


def _flat(text):
    return " ".join(text.split())


def _between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


# Items table --------------------------------------------------------------------------

def test_rental_headers_match_the_reference(html):
    head = _flat(_between(html, 'class="items-table', "</thead>"))
    assert re.findall(r"<th>([^<]*)</th>", head) == [
        "Sr. No.", "Product Description", "Basic Rate / Per month / Per Unit", "Qty.", "No. of Months", "Amount"]


def test_line_note_prints_under_the_description_highlighted_once(html):
    body = _flat(_between(html, '<tbody class="items">', "</tbody>"))
    assert ('<mark><strong>Note:</strong> Rs.1,200.00 towards rental charges of walkie-talkie + Rs.150.00 '
            'towards damages charges of walkie-talkie.</mark>') in body
    # A note typed with its own "Note:" does not print it twice.
    assert "Note: Note:" not in body and "<strong>Note:</strong> Rs.3,850.00" in body


def test_no_remark_column_without_a_real_remark(monkeypatch):
    q = raw_quote()
    q["parts"][0]["items"][0]["remark"] = "   "
    q.update(pdf_service.print_fields(q, ENQUIRY))
    q["parts"] = pdf_service.prepare_parts(q)
    html = _rendered_html(monkeypatch, q)
    assert "Remark" not in _between(html, 'class="items-table', "</thead>") and 'class="remark"' not in html


def test_locations_lose_typed_bullets_and_dashes(html):
    body = _flat(_between(html, '<tbody class="items">', "</tbody>"))
    assert re.findall(r"<li>([^<]*)</li>", body) == [
        "G Tower for Customer Lift.", "H Tower for Customer Lift.", "LG Floor Tower G &amp; H."]
    assert pdf_service.location_lines(["  • x", "–y", "* z", "", " - "]) == ["x", "y", "z"]


def test_quantity_and_months_are_zero_padded(html):
    body = _flat(_between(html, '<tbody class="items">', "</tbody>"))
    assert "10 Nos." in body and "03 Nos." in body and body.count("03 Months") == 2
    assert pdf_service.format_duration(1) == "01" and pdf_service.format_duration(12) == "12"
    assert pdf_service.format_duration("1.5") == "1.5"


def test_single_gst_row_by_default(html):
    totals = _flat(_between(html, '<tbody class="totals">', "</tbody>"))
    assert "GST@18%" in totals and "CGST" not in totals and "SGST" not in totals
    assert '<td class="num">13,770.00</td>' in totals and '<td class="num">90,270.00</td>' in totals


@pytest.mark.parametrize("tax_type, labels", [
    ("GST", ["GST@18%"]), ("CGST/SGST", ["CGST@9%", "SGST@9%"]), ("IGST", ["IGST@18%"])])
def test_tax_display_choices(tax_type, labels):
    assert [r["label"] for r in pdf_service.part_tax_rows(tax_type, 18, "180")] == labels


def test_tax_type_accepts_the_three_choices():
    from app.modules.quotations.schemas import QuotationDraftUpdate
    assert QuotationDraftUpdate(tax_type="CGST/SGST").tax_type == "CGST/SGST"
    with pytest.raises(ValueError):
        QuotationDraftUpdate(tax_type="VAT")


# Letter -------------------------------------------------------------------------------

def test_date_is_dd_mm_yyyy_in_india_time():
    assert pdf_service.format_date("2026-12-01T06:00:00+00:00") == "01-12-2026"
    assert pdf_service.format_date("2026-12-01T20:00:00+00:00") == "02-12-2026"  # 01:30 IST next day
    assert pdf_service.format_date("2026-12-01") == "01-12-2026"


def test_date_and_tagline_print(html):
    assert "<strong>Date:</strong> 01-12-2026" in html
    assert '<p class="letterhead-tagline">(Public Mobile Radio Trunking Services)</p>' in html
    # The letterhead is position:fixed, so it repeats on every page.
    assert re.search(r"\.letterhead-top\s*\{[^}]*position:\s*fixed", CSS)


def test_letter_body_joins_single_line_breaks(html):
    assert ("regarding your requirement for Walkie-talkie &amp; Amplifier (Including Damages). The quotation "
            "for the same is furnished below for your kind consideration:") in html
    assert pdf_service.joined_lines("a\n b \n\nc") == "a b c"


# Terms --------------------------------------------------------------------------------

def test_terms_styling_follows_the_reference(html):
    terms = _between(html, '<div class="terms-html">', "</div>")
    items = re.findall(r"<li>(.*?)</li>", terms, re.DOTALL)
    assert "<strong>Airtech Solutions India Private Limited</strong>" in items[0]
    assert any(i.startswith("<strong>Payment:</strong>") for i in items)
    assert any(i.startswith("<strong>Billing:</strong>") for i in items)
    assert any(i.startswith("<em>The preventive maintenance") for i in items)
    assert any(i.startswith("<mark>Note: Kindly read the scope of work") for i in items)
    # Only term 1 bolds the company name (term "… reserves the right …" stays plain).
    assert sum("<strong>Airtech Solutions" in i for i in items) == 1


def test_terms_wording_is_not_changed():
    plain = re.sub(r"</?(strong|em|mark)>", "", pdf_service.styled_terms(
        "<ol><li>Payment: 7 days.</li><li>Note: Kindly read the scope of work.</li></ol>"))
    assert plain == "<ol><li>Payment: 7 days.</li><li>Note: Kindly read the scope of work.</li></ol>"


# Scope and signatures -----------------------------------------------------------------

def test_scope_page_title_subtitle_and_all_26_rows(html):
    section = html[html.index('<section class="scope-section">'):]
    assert '<h3 class="scope-title">General Guidelines / Scope of Work</h3>' in section
    assert '<p class="scope-subtitle">(For Rental equipment)</p>' in section
    table = _between(section, '<table class="damage-table">', "</table>")
    assert len(re.findall(r'<td class="c-sr">\d+</td>', table)) == 26
    assert '<p class="table-note"><strong>Note:</strong> Above quoted rates are exclusive of GST' in section


def test_seal_and_signature_is_the_last_block(html):
    signatures = html.index('<section class="signature-section">')
    tail = html[signatures:]
    assert tail.count("Seal &amp; Signature") == 2 and f"<strong>{CUSTOMER}</strong>" in tail
    assert "Signature of the Owner" not in html
    # Nothing but closing tags after the signature block.
    after = tail[tail.index("</section>") + len("</section>"):]
    assert re.sub(r"\s+|</(main|td|tr|tbody|table|body|html)>", "", after) == ""


def test_rows_never_split_and_headers_repeat():
    for selector in (r"\.items-table tr", r"\.damage-table tr"):
        assert re.search(selector + r"\s*\{[^}]*break-inside:\s*avoid", CSS), selector
    for selector in (r"\.items-table thead", r"\.damage-table thead"):
        assert re.search(selector + r"\s*\{[^}]*display:\s*table-header-group", CSS), selector
    assert re.search(r"\.signature-section\s*\{[^}]*break-inside:\s*avoid", CSS)


def test_body_font_is_about_10_5_pt():
    assert re.search(r"html,\s*body,\s*\.items-table,\s*\.clauses,\s*\.items-table th\s*\{\s*font-size:\s*10\.5pt", CSS)


# Real render: the reference content fits in 5 pages ----------------------------------

def _chromium_available():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            p.chromium.launch().close()
        return True
    except Exception:
        return False


@pytest.mark.skipif(not _chromium_available(), reason="Playwright Chromium is not installed")
def test_reference_content_fits_in_five_pages(monkeypatch):
    quote = _reference()
    monkeypatch.setattr(pdf_service, "get_quotation", lambda qid: dict(quote))
    data = pdf_service.generate_quotation_pdf("q-ref").getvalue()
    pages = len(re.findall(rb"/Type\s*/Page(?!s)", data))
    assert 1 <= pages <= 5, pages


def test_reference_fixture_has_the_full_scope():
    clauses = raw_quote()["parts"][0]["scope_clauses"]
    assert len(clauses[scope.DAMAGE_CLAUSE_INDEX]["damage_table"]) == 26
