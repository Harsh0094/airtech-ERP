"""Phase 5c (DD-014): the PDF renders a two-part quotation like the 10-10-2026 formats."""
import re

import pytest

from app.modules.quotations import parts, pdf_service, scope
from tests.test_quotation_scope import _pdf_quote, _rendered_html


def _part(position, category, title, items, **extra):
    totals = parts.part_totals(items, extra.get("freight", 0), extra.get("tax_percent", 18),
                               extra.get("security_deposit", 0))
    return {"part_id": f"p{position}", "position": position, "letter": parts.letter(position),
            "category": category, "title": title, "show_tax": True, "note": None, "groups": [],
            "tax_percent": 18, "freight": 0, "security_deposit": 0, "terms": [], "scope_clauses": [],
            "scope_subtitle": None, **totals, **extra,
            "items": items, "item_numbers": parts.item_numbers(items)}


def _numbered(items):
    for item, sr in zip(items, parts.item_numbers(items)):
        item["sr"] = sr
    return items


REMARK = "You need to buy these items because these items cannot be reused."
PART_A_ITEMS = _numbered([
    {"description": "Antenna for Base Station", "quantity": 1, "unit": "Nos", "rate": 4200, "group_no": 1,
     "hsn_code": "852560111", "remark": REMARK},
    {"description": "RF Cable for Base Station", "quantity": 50, "unit": "Mtrs", "rate": 395, "group_no": 1,
     "hsn_code": "85442010", "remark": REMARK},
    {"description": "Installation charges for Amplifier", "quantity": 2, "unit": "Nos", "rate": 10000,
     "group_no": 2, "sac_code": "998716", "remark": REMARK},
])
PART_B_ITEMS = _numbered([
    {"description": "Rental Charges for Walkie-talkie", "quantity": 2, "unit": "Nos", "rate": 900, "duration": 12,
     "sac_code": "997316"},
    {"description": "Rental Charges for Special Amplifier", "quantity": 2, "unit": "Nos", "rate": 3000,
     "duration": 12, "sac_code": "997316", "locations_title": "Locations of Amplifier:",
     "locations": ["Basement 1 = 01 No.", "Terrace = 01 No."]},
])
NOTE = "Please note that the above offer is for Rental of Public Mobile Radio Trunking Walkie-talkie only."


def _two_part_quote(**header):
    rental_scope = scope.default_rental_clauses("Zen Atlantis")
    rental_scope[12]["damage_table"] = scope.damage_rows_for({"walkie_talkie", "amplifier"})
    quote = {
        **_pdf_quote([]), "customer_company": "Zen Atlantis", "company_name": "Zen Atlantis",
        "category": "Outright Sale", "tax_type": "CGST/SGST",
        "body_paragraphs": ["Dear Sir,", "Greetings from Airtech Solutions.",
                            "We have pleasure in quoting for the same as under:"],
        "sender_name": "Prince Bajwa", "sender_mobile": "8108100693", "sender_tel": "+91 22 27895038 / 39",
        "parts": [
            _part(1, "Outright Sale", "Outright offer for accessories of Public Mobile Radio Trunking System",
                  PART_A_ITEMS, show_tax=False,
                  terms=["GST: The GST would be applicable extra at actual.", "Payment: 100% Advance."]),
            _part(2, "Rental", "Rental offer for Walkie-talkie & Amplifier of Public Mobile Radio Trunking System",
                  PART_B_ITEMS, note=NOTE, terms=["Billing: Beginning of Half yearly.", "Jurisdiction clause."],
                  scope_clauses=rental_scope, scope_subtitle="RENTAL EQUIPMENT"),
        ],
        **header,
    }
    return {**quote, "parts": pdf_service.prepare_parts(quote)}


@pytest.fixture
def html(monkeypatch):
    return _rendered_html(monkeypatch, _two_part_quote())


def _section(html, start, end):
    return html[html.index(start):html.index(end, html.index(start))]


def _parts_html(html):
    """(Part A section, Part B section) of the rendered body, split on the part headings."""
    first = html.index('<h3 class="part-title">')
    second = html.index('<h3 class="part-title">', first + 1)
    return html[first:second], html[second:html.index('<section class="closing">')]


def test_part_index_and_headings(html):
    index = _section(html, '<ul class="part-index">', "</ul>")
    assert "Part A:</strong>" in index and "Outright offer for accessories" in index
    assert "Part B:</strong>" in index and "Rental offer for Walkie-talkie &amp; Amplifier" in index
    assert html.count('<h3 class="part-title">') == 2
    assert "Part A: Outright offer for accessories of Public Mobile Radio Trunking System:" in " ".join(html.split())


def test_outright_part_columns_numbering_codes_and_merged_remark(html):
    part_a = _parts_html(html)[0]
    head = " ".join(_section(part_a, "<thead>", "</thead>").split())
    assert re.findall(r"<th>([^<]*)</th>", head) == ["Sr. No.", "Description", "Unit / Rate", "Qty.",
                                                     "Basic Amount", "Remark"]
    body = " ".join(_section(part_a, '<tbody class="items">', "</tbody>").split())
    assert re.findall(r'<td class="center"> (\d[a-z]\.) </td>', body) == ["1a.", "1b.", "2a."]
    assert "<strong>HSN Code: 852560111.</strong>" in body and "<strong>SAC Code: 998716.</strong>" in body
    assert "01 No." in body and "50 Mtrs." in body and "02 Nos." in body
    # One remark cell merged over the three lines.
    assert body.count('<td class="remark"') == 1 and 'rowspan="3"' in body and REMARK in body


def test_outright_part_prints_only_its_total_basic_amount(html):
    totals = " ".join(_section(html, '<tbody class="totals">', "</tbody>").split())
    assert "Total Basic Amount of part A" in totals and '<td class="num">43,950.00</td>' in totals
    assert "CGST" not in totals and "Grand Total" not in totals


def test_rental_part_columns_locations_gst_and_note(html):
    part_b = _parts_html(html)[1]
    head = " ".join(_section(part_b, "<thead>", "</thead>").split())
    assert "Product Description" in head and "Remark" not in head and "No. of Months" in head
    body = " ".join(_section(part_b, '<tbody class="items">', "</tbody>").split())
    assert re.findall(r'<td class="center"> (\d\d\.) </td>', body) == ["01.", "02."]
    assert "12 Months" in body and "<strong>SAC Code: 997316.</strong>" in body
    assert "<mark><strong>Locations of Amplifier:</strong></mark>" in body and "<li>Terrace = 01 No.</li>" in body
    totals = " ".join(_section(part_b, '<tbody class="totals">', "</tbody>").split())
    for label in ("Total Basic Amount of part B", "CGST@9%", "SGST@9%", "Grand Total of part B"):
        assert label in totals
    assert '<td class="num">93,600.00</td>' in totals and '<td class="num">1,10,448.00</td>' in totals
    assert f'<p class="part-note"><strong>Note:</strong> {NOTE}</p>' in part_b


def test_each_part_prints_its_own_terms(html):
    part_a, part_b = _parts_html(html)
    assert "100% Advance" in part_a and "Half yearly" not in part_a
    assert "Half yearly" in _section(part_b, '<section class="terms-section">', "</section>")


def test_closing_block_scope_page_and_signatures_follow_the_parts(html):
    closing = html.index('<section class="closing">')
    scope_at = html.index('<section class="scope-section">')
    signatures = html.index('<section class="signature-section">')
    assert html.rindex('<section class="part">') < closing < scope_at < signatures
    assert "Mob. No: 8108100693" in html[closing:scope_at]
    scope_html = html[scope_at:signatures]
    assert html.count('<section class="scope-section">') == 1  # only the Rental part has a scope
    assert "(For Rental equipment)" in scope_html and "<strong>“Zen Atlantis”</strong>" in scope_html
    assert "GP Antenna for Base Station / Amplifier" in scope_html


def test_igst_prints_one_row(monkeypatch):
    html = _rendered_html(monkeypatch, _two_part_quote(tax_type="IGST"))
    totals = " ".join(html[html.index("Total Basic Amount of part B"):].split())
    assert "IGST@18%" in totals and "CGST" not in totals


def test_show_tax_on_an_outright_part_prints_its_gst(monkeypatch):
    quote = _two_part_quote()
    quote["parts"][0]["show_tax"] = True
    html = _rendered_html(monkeypatch, quote)
    part_a = _parts_html(html)[0]
    assert "CGST@9%" in part_a and "Grand Total of part A" in part_a


def test_single_part_quotation_keeps_plain_labels(monkeypatch):
    quote = _two_part_quote()
    quote["parts"] = quote["parts"][1:]
    html = _rendered_html(monkeypatch, quote)
    assert '<ul class="part-index">' not in html and '<h3 class="part-title">' not in html
    totals = " ".join(_section(html, '<tbody class="totals">', "</tbody>").split())
    assert "Total Basic Amount</td>" in totals and "Grand Total</td>" in totals and "of part" not in totals


@pytest.mark.parametrize("quantity, unit, expected", [
    (1, "Nos", "01 No."), (2, "Nos.", "02 Nos."), (300, "Mtrs", "300 Mtrs."), (1, "Mtrs", "01 Mtr."),
    (2.5, "Mtrs", "2.5 Mtrs."), (12, "", "12"),
])
def test_quantity_display(quantity, unit, expected):
    assert pdf_service.quantity_display(quantity, unit) == expected


def test_remark_spans_merge_consecutive_equal_remarks():
    items = [{"remark": "A"}, {"remark": "A"}, {}, {"remark": "B"}, {"remark": "A"}]
    assert pdf_service.remark_spans(items) == [2, 0, 1, 1, 1]


def test_cgst_sgst_split_puts_rounding_paise_on_sgst():
    rows = pdf_service.part_tax_rows("CGST/SGST", 18, "100.01")
    assert [r["label"] for r in rows] == ["CGST@9%", "SGST@9%"]
    assert [r["amount"] for r in rows] == [pdf_service.format_money("50.01"), pdf_service.format_money("50.00")]
