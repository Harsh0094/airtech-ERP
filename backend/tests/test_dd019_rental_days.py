"""QA round 1, step 3 (DD-019): Days/Months per Rental line with a separate daily price,
the security deposit only from 30 days, the Rental totals order and the per-line note."""
import json
import re
from decimal import Decimal
from pathlib import Path

import pytest

from app.modules.products import service as product_service
from app.modules.quotations import parts, pdf_service
from app.modules.quotations import service as quotation_service
from app.modules.quotations.schemas import QuotationItemIn, QuotationPartIn
from tests.conftest import FakeDB
from tests.reference_rental import CUSTOMER, raw_quote
from tests.test_quotation_scope import _rendered_html

MIGRATION = Path(__file__).resolve().parents[1] / "migrations" / "025_rental_days_and_line_notes.sql"
P1 = "b1000000-0000-4000-8000-000000000001"
P2 = "b1000000-0000-4000-8000-000000000002"


# Migration -----------------------------------------------------------------------------

def test_migration_025_only_adds_columns():
    sql = MIGRATION.read_text(encoding="utf-8")
    body = "\n".join(line for line in sql.splitlines() if not line.startswith("--"))
    statements = [s.strip() for s in body.split(";") if s.strip()]
    assert "ADD COLUMN IF NOT EXISTS rental_price_daily NUMERIC(12,2)" in body
    assert "quotation_parts ADD COLUMN IF NOT EXISTS duration_unit" in body
    assert "quotation_items ADD COLUMN IF NOT EXISTS note TEXT" in body
    assert not re.search(r"\b(DROP|DELETE|UPDATE|RENAME|TRUNCATE)\b", body, re.IGNORECASE)
    # scripts/migrate.py splits on ";", so the comments must not contain one.
    assert all(";" not in line for line in sql.splitlines() if line.startswith("--"))
    assert len(statements) == 3


# Day / month and the deposit rule --------------------------------------------------------

@pytest.mark.parametrize("duration, unit, days", [
    (3, "day", 3), (29, "day", 29), (30, "day", 30), (1, "month", 30), (12, None, 360), ("1.5", "month", 45)])
def test_line_days(duration, unit, days):
    assert parts.line_days({"duration": duration, "duration_unit": unit}) == Decimal(str(days))


@pytest.mark.parametrize("duration, unit, deposit", [
    (2, "day", 0), (29, "day", 0), (30, "day", 10000), (1, "month", 10000), (3, None, 10000)])
def test_deposit_only_from_30_days(duration, unit, deposit):
    item = {"quantity": 2, "deposit_per_unit": 5000, "duration": duration, "duration_unit": unit}
    assert parts.deposit_total([item]) == Decimal(deposit)


def test_deposit_counts_only_the_long_lines():
    short = {"quantity": 10, "deposit_per_unit": 5000, "duration": 3, "duration_unit": "day"}
    long = {"quantity": 2, "deposit_per_unit": 10000, "duration": 12, "duration_unit": "month"}
    assert parts.deposit_total([short, long]) == Decimal("20000")


def _build(monkeypatch, items, part_unit=None, **spec):
    monkeypatch.setattr(quotation_service, "_check_products", lambda db, items: None)
    monkeypatch.setattr(quotation_service, "_deposit_rates", lambda db, ids: {str(i): Decimal("5000") for i in ids})
    part = QuotationPartIn(category="Rental", duration_unit=part_unit, items=items, **spec)
    return quotation_service._build_part(FakeDB(), {"company_name": CUSTOMER}, part.model_dump(), 1)


def test_short_rental_computes_no_deposit_and_override_is_kept(monkeypatch):
    items = [{"description": "Radio", "product_id": P1, "quantity": 10, "rate": 80, "duration": 3,
              "duration_unit": "day"}]
    built = _build(monkeypatch, items)
    assert built["security_deposit"] == Decimal("0") and built["deposit_computed"] == Decimal("0")
    # No refund clause without a deposit.
    assert not any("refund the security deposit" in c["text"].lower() for c in built["scope_clauses"])
    overridden = _build(monkeypatch, items, security_deposit=Decimal("2500"), deposit_overridden=True)
    assert overridden["security_deposit"] == Decimal("2500") and overridden["deposit_overridden"] is True
    # The deposit is not taxed.
    assert overridden["tax_amount"] == Decimal("432.00")
    assert overridden["total_amount"] == Decimal("2400") + Decimal("432") + Decimal("2500")


def test_part_default_unit_and_rate_unit_fill_lines(monkeypatch):
    items = [{"description": "Radio", "product_id": P1, "quantity": 2, "rate": 80, "duration": 3},
             {"description": "Amplifier", "product_id": P2, "quantity": 1, "rate": 4000, "duration": 1,
              "duration_unit": "month", "rate_unit": "per month"}]
    built = _build(monkeypatch, items, part_unit="day")
    assert built["duration_unit"] == "day"
    first, second = built["items"]
    assert first["duration_unit"] == "day" and first["rate_unit"] == "per day"
    assert second["duration_unit"] == "month" and second["rate_unit"] == "per month"
    # Only the month line (30 days) carries a deposit.
    assert built["security_deposit"] == Decimal("5000")


def test_non_rental_part_has_no_default_unit(monkeypatch):
    monkeypatch.setattr(quotation_service, "_check_products", lambda db, items: None)
    part = QuotationPartIn(category="CAMC", duration_unit="day",
                           items=[{"description": "AMC", "quantity": 1, "rate": 100, "duration": 12}])
    assert quotation_service._build_part(FakeDB(), {}, part.model_dump(), 1)["duration_unit"] is None


def test_item_schema_checks_unit_and_note():
    assert QuotationItemIn(description="x", quantity=1, duration_unit="day", note="  ").note is None
    with pytest.raises(ValueError):
        QuotationItemIn(description="x", quantity=1, duration_unit="week")
    with pytest.raises(ValueError):
        QuotationItemIn(description="x", quantity=1, note="n" * 1001)


def test_items_and_parts_store_unit_and_note():
    db = FakeDB()
    quotation_service._insert_parts(db, "q1", [{
        "part_id": "p1", "position": 1, "category": "Rental", "duration_unit": "day", "groups": [],
        "items": [{"description": "Radio", "quantity": 1, "rate": 80, "duration": 3, "duration_unit": "day",
                   "rate_unit": "per day", "note": "Rs.70 rental + Rs.10 damages"}]}])
    (part_sql, part_params), (item_sql, item_params) = db.statements
    assert "duration_unit" in part_sql and part_params["duration_unit"] == "day"
    assert "duration_unit" in item_sql and "note" in item_sql
    assert item_params["duration_unit"] == "day" and item_params["note"] == "Rs.70 rental + Rs.10 damages"


def test_unit_and_note_changes_are_recorded_in_draft_history():
    assert "duration_unit" in quotation_service._ITEM_KEYS and "note" in quotation_service._ITEM_KEYS
    assert "duration_unit" in quotation_service._PART_KEYS


# Product master --------------------------------------------------------------------------

def test_product_daily_price_is_optional_and_flagged_when_missing():
    row = {"product_id": P1, "category_id": P2, "sale_price": None, "rental_price": Decimal("1200"),
           "rental_price_daily": None, "gst_rate": 18, "status": "Active"}
    out = product_service._out(row)
    assert out["rental_price_daily"] is None and out["rental_price_daily_missing"] is True
    assert out["rental_price_missing"] is False
    out = product_service._out({**row, "rental_price_daily": Decimal("80")})
    assert out["rental_price_daily"] == 80.0 and out["rental_price_daily_missing"] is False


def test_product_daily_price_is_editable_imported_and_exported():
    assert "rental_price_daily" in product_service.EDITABLE
    assert "rental_price_daily" in product_service.DECIMAL_FIELDS
    assert "rental_price_daily" in product_service.COLUMNS
    assert product_service._header_key("Rental price per day") == "rental_price_daily"
    assert "p.rental_price_daily" in product_service.SELECT


# PDF -----------------------------------------------------------------------------------

ENQUIRY = {"company_name": CUSTOMER, "customer_name": CUSTOMER, "address": "Thane"}


def _render(monkeypatch, units, deposit=0):
    q = raw_quote()
    part = q["parts"][0]
    for item, unit in zip(part["items"], units):
        item["duration_unit"] = unit
    if deposit:
        totals = parts.part_totals(part["items"], 0, 18, deposit)
        part.update({**totals, "security_deposit": deposit})
    q.update(pdf_service.print_fields(q, ENQUIRY))
    q["parts"] = pdf_service.prepare_parts(q)
    html = _rendered_html(monkeypatch, q)
    head = " ".join(html[html.index('class="items-table'):html.index("</thead>", html.index('class="items-table'))].split())
    body = " ".join(html[html.index('<tbody class="items">'):html.index("</tbody>", html.index('<tbody class="items">'))].split())
    totals = " ".join(html[html.index('<tbody class="totals">'):html.index("</tbody>", html.index('<tbody class="totals">'))].split())
    return head, body, totals


def test_pdf_days_headers_and_cells(monkeypatch):
    head, body, _ = _render(monkeypatch, ["day", "day"])
    assert "<th>Basic Rate / Per day / Per Unit</th>" in head and "<th>No. of Days</th>" in head
    assert body.count("03 Days") == 2 and "Months" not in body and 'class="rate-unit"' not in body


def test_pdf_months_stay_as_before(monkeypatch):
    head, body, _ = _render(monkeypatch, [None, "month"])
    assert "<th>Basic Rate / Per month / Per Unit</th>" in head and "<th>No. of Months</th>" in head
    assert body.count("03 Months") == 2


def test_pdf_mixed_units_print_the_unit_under_each_rate(monkeypatch):
    head, body, _ = _render(monkeypatch, ["day", "month"])
    assert "<th>Basic Rate / Per Unit</th>" in head and "<th>Duration</th>" in head
    assert '<div class="rate-unit">per day</div>' in body and '<div class="rate-unit">per month</div>' in body
    assert "03 Days" in body and "03 Months" in body


def test_duration_label():
    assert pdf_service.duration_label(1, "day") == "01 Day"
    assert pdf_service.duration_label(3, "day") == "03 Days"
    assert pdf_service.duration_label(12, "month") == "12 Months"


def test_pdf_rental_totals_order_with_a_deposit(monkeypatch):
    _, _, totals = _render(monkeypatch, [None, None], deposit=Decimal("50000"))
    labels = re.findall(r'<td colspan="\d+" class="label">([^<]+)</td>', totals)
    assert [label.strip() for label in labels] == [
        "Rental Charges", "GST@18% on Rental Charges", "Total Rental Charges (incl. GST)",
        "Refundable Security Deposit (no GST)", "Total Amount Payable (incl. refundable deposit)"]
    amounts = re.findall(r'<td class="num">([^<]+)</td>', totals)
    assert amounts == ["76,500.00", "13,770.00", "90,270.00", "50,000.00", "1,40,270.00"]
    assert "Total Basic Amount" not in totals


def test_pdf_without_a_deposit_keeps_the_reference_rows(monkeypatch):
    _, _, totals = _render(monkeypatch, [None, None])
    labels = [l.strip() for l in re.findall(r'class="label">([^<]+)</td>', totals)]
    assert labels == ["Total Basic Amount", "GST@18%", "Grand Total"]


def test_per_part_pdf_uses_the_same_rental_totals(monkeypatch):
    q = raw_quote()
    part = q["parts"][0]
    part.update({**parts.part_totals(part["items"], 0, 18, 50000), "security_deposit": 50000})
    narrowed = pdf_service.only_part(q, 0)
    narrowed.update(pdf_service.print_fields(narrowed, ENQUIRY))
    narrowed["parts"] = pdf_service.prepare_parts(narrowed)
    html = _rendered_html(monkeypatch, narrowed)
    assert "Total Rental Charges (incl. GST)" in html and "Total Amount Payable (incl. refundable deposit)" in html


def test_line_note_prints_from_the_new_field(monkeypatch):
    _, body, _ = _render(monkeypatch, [None, None])
    assert body.count("<mark><strong>Note:</strong>") == 2
