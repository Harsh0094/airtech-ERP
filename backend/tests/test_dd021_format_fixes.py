"""DD-021: format fixes from the reference Rental comparison (04 Dec): letter paragraph
rule (#16), "Product Code:" per sale type (#17), "along with" text (#18) and the Rental
deposit switch (auto / none)."""
import json
import re
from decimal import Decimal
from pathlib import Path

import pytest

from app.modules.products import service as product_service
from app.modules.quotations import pdf_service
from app.modules.quotations import service as quotation_service
from app.modules.quotations.schemas import QuotationPartIn
from tests.conftest import FakeDB, FakeResult
from tests.reference_rental import CUSTOMER, raw_quote
from tests.test_quotation_scope import _rendered_html

API = "/api/v1"
MIGRATION = Path(__file__).resolve().parents[1] / "migrations" / "026_along_with_and_deposit_mode.sql"
ENQUIRY = {"company_name": CUSTOMER, "customer_name": CUSTOMER, "address": "Thane"}

# The reference letter as Sales type it: single line breaks only.
TYPED_LETTER = ("Dear Sir,\nGreetings from Airtech Solutions.\nThis is with reference to your discussion with "
                "Mr. Ravi Kumar, regarding your requirement for\nWalkie-talkie & Amplifier (Including Damages). "
                "The quotation for the same is furnished below for your\nkind consideration:")


# #16 letter paragraphs ----------------------------------------------------------------------

def test_reference_letter_keeps_its_paragraphs_and_joins_wrapped_lines():
    assert pdf_service.printed_blocks(TYPED_LETTER) == [
        "Dear Sir,",
        "Greetings from Airtech Solutions.",
        "This is with reference to your discussion with Mr. Ravi Kumar, regarding your requirement for "
        "Walkie-talkie & Amplifier (Including Damages). The quotation for the same is furnished below for your "
        "kind consideration:",
    ]


@pytest.mark.parametrize("text, blocks", [
    ("line one\nline two", ["line one line two"]),
    ("Ends here.\nNext one", ["Ends here.", "Next one"]),
    ("Dear Mr. Joshi\nGreetings from Airtech Solutions", ["Dear Mr. Joshi", "Greetings from Airtech Solutions"]),
    ("as under\nWe take this opportunity to thank you", ["as under", "We take this opportunity to thank you"]),
    ("  \n\n", []),
])
def test_printed_blocks_rule(text, blocks):
    assert pdf_service.printed_blocks(text) == blocks


def test_pdf_prints_the_typed_letter_as_three_paragraphs(monkeypatch):
    q = {**raw_quote(), "body_text": TYPED_LETTER}
    q.update(pdf_service.print_fields(q, ENQUIRY))
    assert len(q["body_paragraphs"]) == 3 and q["body_paragraphs"][0] == "Dear Sir,"


# #17 Product Code line ----------------------------------------------------------------------

def _with_codes(category, rules=None):
    q = raw_quote()
    q["parts"][0]["category"] = category
    for item in q["parts"][0]["items"]:
        item["product_code"] = "KEN-NX3220"
    if rules is not None:
        q["print_product_code"] = rules
    q.update(pdf_service.print_fields(q, ENQUIRY))
    q["parts"] = pdf_service.prepare_parts(q)
    return q


def test_rental_does_not_print_the_product_code_by_default(monkeypatch):
    html = _rendered_html(monkeypatch, _with_codes("Rental"))
    assert "Product Code:" not in html


def test_other_sale_types_still_print_it(monkeypatch):
    html = _rendered_html(monkeypatch, _with_codes("Outright Sale"))
    assert "Product Code: KEN-NX3220" in html


def test_admin_configuration_can_switch_it(monkeypatch):
    html = _rendered_html(monkeypatch, _with_codes("Rental", {"Rental": True, "Outright Sale": False}))
    assert "Product Code: KEN-NX3220" in html
    assert pdf_service.shows_product_code({"Rental": True, "Outright Sale": False}, "Outright Sale") is False
    assert pdf_service.shows_product_code("not a dict", "Rental") is False


def test_print_rules_come_from_configuration(monkeypatch):
    monkeypatch.setattr(pdf_service, "get_config_value", lambda db, key, default: {"CAMC": False}
                        if key == pdf_service.PRINT_PRODUCT_CODE_KEY else default)
    assert pdf_service.print_product_code_rules(None) == {"CAMC": False}
    monkeypatch.setattr(pdf_service, "get_config_value", lambda db, key, default: ["bad"])
    assert pdf_service.print_product_code_rules(None) == pdf_service.DEFAULT_PRINT_PRODUCT_CODE


# Migration 026 ----------------------------------------------------------------------------

def test_migration_026_adds_columns_and_fills_only_empty_texts():
    sql = MIGRATION.read_text(encoding="utf-8")
    body = "\n".join(line for line in sql.splitlines() if not line.startswith("--"))
    assert "product_categories ADD COLUMN IF NOT EXISTS along_with_text VARCHAR(500)" in body
    assert "products ADD COLUMN IF NOT EXISTS along_with_text VARCHAR(500)" in body
    assert "quotation_parts ADD COLUMN IF NOT EXISTS deposit_mode VARCHAR(10)" in body
    updates = re.findall(r"UPDATE[^;]+", body)
    assert len(updates) == 2 and all("along_with_text IS NULL" in u for u in updates)
    assert not re.search(r"\b(DROP|DELETE|RENAME|TRUNCATE)\b", body, re.IGNORECASE)
    assert all(";" not in line for line in sql.splitlines() if line.startswith("--"))


# #18 along with ---------------------------------------------------------------------------

def test_product_along_with_falls_back_to_its_category():
    row = {"product_id": "p", "category_id": "c", "sale_price": None, "rental_price": None, "status": "Active",
           "along_with_text": None, "category_along_with_text": "N-male Connectors, T-Connectors etc."}
    assert product_service._out(row)["along_with"] == "N-male Connectors, T-Connectors etc."
    assert product_service._out({**row, "along_with_text": "Own text"})["along_with"] == "Own text"
    assert product_service._out({**row, "category_along_with_text": None})["along_with"] is None
    assert "along_with_text" in product_service.EDITABLE


class CategoryDB(FakeDB):
    def execute(self, statement, params=None):
        sql = str(statement)
        self.statements.append((sql, params or {}))
        if sql.strip().startswith("SELECT category_id"):
            return FakeResult([{"category_id": "c", "name": "Amplifier", "status": "Active",
                                "deposit_per_unit": Decimal("10000"), "along_with_text": None}])
        return FakeResult()


def _audits(db):
    return [p for s, p in db.statements if "INSERT INTO product_category_audit" in s]


CAT = "a1000000-0000-4000-8000-000000000003"


def test_category_along_with_text_is_saved_and_audited():
    db = CategoryDB()
    out = product_service.update_category(db, CAT, {"along_with_text": "  N-male Connectors etc. "}, {"user_id": "u"})
    assert out["along_with_text"] == "N-male Connectors etc."
    (audit,) = _audits(db)
    assert audit["action"] == "category_updated"
    assert json.loads(audit["after"]) == {"along_with_text": "N-male Connectors etc."}


def test_category_deposit_alone_keeps_its_audit_action():
    db = CategoryDB()
    product_service.update_category(db, CAT, {"deposit_per_unit": Decimal("12000")}, {"user_id": "u"})
    (audit,) = _audits(db)
    assert audit["action"] == "deposit_updated"


def test_unchanged_category_writes_nothing():
    db = CategoryDB()
    product_service.update_category(db, CAT, {"along_with_text": "  ", "deposit_per_unit": Decimal("10000")},
                                    {"user_id": "u"})
    assert _audits(db) == [] and db.commits == 0


# Deposit switch ----------------------------------------------------------------------------

P1 = "b1000000-0000-4000-8000-000000000001"
REFUND = "refund the security deposit"


def _build(monkeypatch, previous=None, default=None, **spec):
    monkeypatch.setattr(quotation_service, "_check_products", lambda db, items: None)
    monkeypatch.setattr(quotation_service, "_deposit_rates", lambda db, ids: {str(i): Decimal("5000") for i in ids})
    if default is not None:
        monkeypatch.setattr(quotation_service, "get_config_value",
                            lambda db, key, fallback=None: default if key == quotation_service.RENTAL_DEPOSIT_DEFAULT_KEY
                            else fallback)
    part = QuotationPartIn(category="Rental", items=[{"description": "Radio", "product_id": P1, "quantity": 2,
                                                      "rate": 1000, "duration": 3}], **spec)
    return quotation_service._build_part(FakeDB(), {"company_name": CUSTOMER}, part.model_dump(), 1, previous)


def test_auto_is_the_code_default(monkeypatch):
    built = _build(monkeypatch)
    assert built["deposit_mode"] == "auto" and built["security_deposit"] == Decimal("10000")
    assert any(REFUND in c["text"].lower() for c in built["scope_clauses"])


def test_none_charges_no_deposit_without_a_changed_tag(monkeypatch):
    built = _build(monkeypatch, deposit_mode="none", security_deposit=Decimal("10000"))
    assert built["deposit_mode"] == "none" and built["security_deposit"] == Decimal("0")
    assert built["deposit_overridden"] is False
    assert not any(REFUND in c["text"].lower() for c in built["scope_clauses"])
    assert built["total_amount"] == Decimal("6000") + Decimal("1080")


def test_admin_default_applies_to_new_parts(monkeypatch):
    assert _build(monkeypatch, default="none")["deposit_mode"] == "none"
    assert _build(monkeypatch, default="bogus")["deposit_mode"] == "auto"


def test_a_saved_part_keeps_its_choice_and_null_means_auto(monkeypatch):
    previous = {"category": "Rental", "deposit_mode": "none", "items": []}
    assert _build(monkeypatch, previous=previous, default="auto")["deposit_mode"] == "none"
    older = {"category": "Rental", "deposit_mode": None, "items": []}
    assert _build(monkeypatch, previous=older, default="none")["deposit_mode"] == "auto"


def test_non_rental_parts_have_no_deposit_mode(monkeypatch):
    monkeypatch.setattr(quotation_service, "_check_products", lambda db, items: None)
    part = QuotationPartIn(category="CAMC", deposit_mode="none", items=[{"description": "AMC", "quantity": 1}])
    assert quotation_service._build_part(FakeDB(), {}, part.model_dump(), 1)["deposit_mode"] is None


def test_deposit_mode_is_stored_and_tracked():
    db = FakeDB()
    quotation_service._insert_parts(db, "q1", [{"part_id": "p1", "position": 1, "category": "Rental",
                                                "deposit_mode": "none", "groups": [], "items": []}])
    sql, params = db.statements[0]
    assert "deposit_mode" in sql and params["deposit_mode"] == "none"
    assert "deposit_mode" in quotation_service._PART_KEYS


@pytest.mark.parametrize("role", ["Admin", "Sales", "Sales Manager", "SDE"])
def test_form_defaults_endpoint(client_as, role):
    response = client_as(role).get(f"{API}/quotations/form-defaults")
    assert response.status_code == 200 and response.json() == {"rental_deposit_default": "auto"}


@pytest.mark.parametrize("role", ["Store Team", "Accounts", "Order / Store"])
def test_form_defaults_is_for_quotation_writers(client_as, role):
    assert client_as(role).get(f"{API}/quotations/form-defaults").status_code == 403
