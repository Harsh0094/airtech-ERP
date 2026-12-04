"""Phase 4c / DD-013: rental Scope of Work, damage-charge table and its snapshot."""
import json
import re

import pytest

from app.modules.quotations import scope
from app.modules.quotations import service as quotation_service
from app.modules.quotations.schemas import QuotationCreate, QuotationDraftUpdate
from tests.conftest import FakeDB, FakeResult

API = "/api/v1"
QID = "c5000000-0000-4000-8000-000000000001"
ENQ = "e5000000-0000-4000-8000-000000000001"
SALES = {"user_id": "00000000-0000-0000-0000-000000000001", "role": "Sales", "name": "S"}

P_HANDSET = "b5000000-0000-4000-8000-000000000001"
P_BASE = "b5000000-0000-4000-8000-000000000002"
P_AMP = "b5000000-0000-4000-8000-000000000003"
P_ACCESSORY = "b5000000-0000-4000-8000-000000000004"
PRODUCT_CATEGORIES = {P_HANDSET: "Handset", P_BASE: "Base Station", P_AMP: "Amplifier", P_ACCESSORY: "Accessory"}

ENQUIRY = {"enquiry_id": ENQ, "status": "New", "created_by_user_id": SALES["user_id"],
           "assigned_to_user_id": None, "company_name": "Acme Builders", "customer_name": "Ravi",
           "contact_person": "Mr. Joshi"}

FIRST_CLAUSE = ("The equipment to be used by the representatives of “Acme Builders” "
                "hereinafter called “The User”.")
REFUND = "refund the security deposit"

WALKIE_SR = list(range(1, 16))
SHARED_SR = list(range(16, 25))


class ScopeDB(FakeDB):
    """Answers the enquiry row and product master lookups."""

    def __init__(self, enquiry=ENQUIRY):
        super().__init__()
        self.enquiry = enquiry

    def execute(self, statement, params=None):
        sql, params = str(statement), params or {}
        self.statements.append((sql, params))
        if "JOIN product_categories" in sql and "ids" in params:
            return FakeResult([{"product_id": i, "category": PRODUCT_CATEGORIES[i]}
                               for i in params["ids"] if i in PRODUCT_CATEGORIES])
        if "FROM products" in sql:
            return FakeResult([{"product_id": i} for i in params["ids"] if i in PRODUCT_CATEGORIES])
        if "FROM sales_enquiries" in sql and self.enquiry:
            return FakeResult([self.enquiry])
        return FakeResult()


def _rows(clauses):
    return [c for c in clauses if "damage_table" in c][0]["damage_table"]


def _sr(clauses):
    return [r["sr"] for r in _rows(clauses)]


ALL_SR = list(range(1, 27))


def _filtered_sr(items):
    """DD-013's equipment filter (kept as a helper). DD-018: new quotations use all rows."""
    found = scope.scope_equipment(items, scope.product_categories(ScopeDB(), items))
    return [r["sr"] for r in scope.damage_rows_for(found)]


# ---------------------------------------------------------------------------
# Default clauses
# ---------------------------------------------------------------------------

def test_rental_scope_has_the_24_format_clauses_plus_deposit_clause():
    clauses = scope.build_scope(ScopeDB(), "Rental", "Acme Builders", [], deposit=5000)
    # DD-014: the 24 clauses of the 10-10-2026 formats, then the refund clause (deposit > 0).
    assert len(clauses) == 25
    assert [c["text"] for c in clauses[:24]] == [
        t.format(customer="Acme Builders") for t in scope.RENTAL_SCOPE_TEXT]
    assert clauses[24]["text"] == scope.DEPOSIT_CLAUSE
    assert clauses[0]["text"] == FIRST_CLAUSE
    assert "for the attention of “Acme Builders” in the case of the User." in clauses[3]["text"]
    assert not any("{customer}" in c["text"] for c in clauses)
    assert clauses[22]["text"] == "Jurisdiction: Navi Mumbai."
    assert "in the beginning of month" in clauses[19]["text"]
    # The damage table hangs off the "charges mentioned below table" clause, with the note.
    assert "charges mentioned below table" in clauses[12]["text"]
    assert clauses[12]["table_note"] == scope.TABLE_NOTE


def test_format_wording_and_rates_of_the_damage_table():
    rows = {r["sr"]: r for r in scope.damage_rows_for({"base_station", "amplifier"})}
    assert rows[22]["rate"] == "425"
    assert rows[16]["description"] == "GP Antenna for Base Station / Amplifier"
    assert all("base_only" not in r for r in rows.values())
    # Base station without an amplifier: the "Base Station" wording of the Walkie+Base format.
    base = {r["sr"]: r for r in scope.damage_rows_for({"walkie_talkie", "base_station"})}
    assert base[16]["description"] == "GP Antenna for Base Station"
    assert base[24]["description"] == "Keypad of Base Radio"
    assert 26 not in base
    # Amplifier only keeps the shared wording.
    amp = {r["sr"]: r for r in scope.damage_rows_for({"amplifier"})}
    assert amp[17]["description"] == "DC Cable for Base Station/Amplifier"


def test_customer_falls_back_to_customer_name_then_the_user():
    assert scope.customer_for({"company_name": "", "customer_name": "Ravi"}) == "Ravi"
    assert scope.default_rental_clauses("")[0]["text"].count("“The User”") == 2


def test_outright_sale_and_others_have_no_default_scope():
    for category in ("Outright Sale", "Airtime/Frequency", "CAMC", "NAMC"):
        assert scope.build_scope(ScopeDB(), category, "Acme", [{"description": "walkie"}], 1) == []
    assert scope.scope_subtitle("Rental") == "RENTAL EQUIPMENT"
    assert scope.scope_subtitle("CAMC") == "CAMC"


# ---------------------------------------------------------------------------
# Damage table: DD-018 prints all 26 rows; the DD-013 equipment filter stays as a helper
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("items", [[{"product_id": P_HANDSET}], [{"description": "Signal amplifier"}], []])
def test_new_rental_scope_always_lists_all_26_damage_rows(items):
    assert _sr(scope.build_scope(ScopeDB(), "Rental", "Acme", items, deposit=1)) == ALL_SR


@pytest.mark.parametrize("items, expected", [
    ([{"product_id": P_HANDSET, "description": "Kenwood NX"}], WALKIE_SR),
    ([{"product_id": P_BASE, "description": "Kenwood TK-7302"}], SHARED_SR + [25]),
    ([{"product_id": P_AMP, "description": "Repeater"}], SHARED_SR + [26]),
    ([{"product_id": P_BASE}, {"product_id": P_AMP}], SHARED_SR + [25, 26]),
    ([{"product_id": P_HANDSET}, {"product_id": P_BASE}], WALKIE_SR + SHARED_SR + [25]),
    ([{"product_id": P_ACCESSORY, "description": "Charger for walkie-talkie"}], []),
])
def test_damage_rows_follow_the_product_master_category(items, expected):
    assert _filtered_sr(items) == expected


@pytest.mark.parametrize("item, expected", [
    ({"description": "Two way portable radio"}, WALKIE_SR),
    ({"description": "Radio", "product_code": "HT-100"}, WALKIE_SR),
    ({"description": "VHF Base Radio"}, SHARED_SR + [25]),
    ({"description": "Signal amplifier"}, SHARED_SR + [26]),
    ({"description": "Installation charges"}, []),
])
def test_free_text_lines_use_the_old_keyword_matching(item, expected):
    assert _filtered_sr([item]) == expected


def test_unknown_product_falls_back_to_keywords():
    items = [{"product_id": "b5000000-0000-4000-8000-0000000000ff", "description": "Walkie-talkie"}]
    assert _filtered_sr(items) == WALKIE_SR


# ---------------------------------------------------------------------------
# Security deposit clause
# ---------------------------------------------------------------------------

def test_refund_clause_is_dropped_without_a_deposit():
    with_deposit = scope.build_scope(ScopeDB(), "Rental", "Acme", [], deposit="2500")
    without = scope.build_scope(ScopeDB(), "Rental", "Acme", [], deposit=0)
    assert REFUND in with_deposit[-1]["text"].lower()
    assert len(without) == 24 and not any(REFUND in c["text"].lower() for c in without)


# ---------------------------------------------------------------------------
# Create / draft edit / revision snapshot
# ---------------------------------------------------------------------------

def _create(monkeypatch, category="Rental", deposit=0, **extra):
    db = ScopeDB()
    monkeypatch.setattr(quotation_service, "sync_enquiry_status", lambda *a, **k: None)
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: {"quotation_id": qid})
    payload = QuotationCreate(
        enquiry_id=ENQ, category=category, subject="Radios on rent", security_deposit=deposit,
        items=[{"description": "Kenwood NX-3220", "product_id": P_HANDSET, "quantity": 10, "rate": 500}],
        **extra)
    quotation_service.create_quotation(db, payload, SALES)
    return next(p for s, p in db.statements if "INSERT INTO quotations" in s)


def test_create_rental_snapshots_the_generated_scope(monkeypatch):
    params = _create(monkeypatch, deposit=0)
    clauses = json.loads(params["scope"])
    assert params["scope_subtitle"] == "RENTAL EQUIPMENT"
    assert clauses[0]["text"] == FIRST_CLAUSE
    assert len(clauses) == 24  # no deposit -> no refund clause
    assert _sr(clauses) == ALL_SR


def test_create_outright_sale_has_empty_scope(monkeypatch):
    params = _create(monkeypatch, category="Outright Sale")
    assert json.loads(params["scope"]) == []
    assert params["scope_subtitle"] == "Outright Sale"


def test_create_stores_an_edited_scope_as_sent(monkeypatch):
    edited = [{"text": "Clause one, edited."},
              {"text": "Damage charges as below:", "damage_table": [{"sr": 7, "description": "Battery", "rate": "4200"}],
               "table_note": "Exclusive of GST."},
              "Plain string clause", "  "]
    params = _create(monkeypatch, deposit=1000, scope_clauses=edited)
    assert json.loads(params["scope"]) == [
        {"text": "Clause one, edited."},
        {"text": "Damage charges as below:",
         "damage_table": [{"sr": 7, "description": "Battery", "rate": "4200"}], "table_note": "Exclusive of GST."},
        {"text": "Plain string clause"},
    ]


def test_create_with_empty_list_keeps_an_empty_rental_scope(monkeypatch):
    assert json.loads(_create(monkeypatch, scope_clauses=[])["scope"]) == []


def _draft(**extra):
    stored = scope.build_scope(ScopeDB(), "Rental", "Acme Builders", [{"product_id": P_HANDSET}], deposit=1000)
    return {"quotation_id": QID, "quotation_number": "QT-1", "enquiry_id": ENQ, "status": "Draft",
            "category": "Rental", "is_latest_revision": True, "validity_days": 30, "tax_type": "GST",
            "items": [{"description": "K90", "product_id": P_HANDSET, "quantity": 2, "unit": "Nos",
                       "rate": 100, "rate_unit": None, "duration": 1}],
            "freight": 0, "tax_percent": 18, "security_deposit": 1000, "subtotal": 200,
            "taxable_amount": 200, "tax_amount": 36, "total_amount": 1236,
            "terms": [], "payment_terms": None, "billing_terms": None, "master_terms_snapshot": None,
            "scope_clauses": stored, "scope_subtitle": "RENTAL EQUIPMENT",
            "attendees": [], "body_text": "Dear Sir,", **extra}


def _patch(monkeypatch, body, draft=None):
    db = ScopeDB()
    draft = draft or _draft()
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: draft)
    quotation_service.update_draft(db, QID, QuotationDraftUpdate(**body), SALES)
    return db


def _column_update(db):
    return next(p for s, p in db.statements if s.startswith("UPDATE quotations SET") and "subtotal=" not in s)


def _history_changes(db):
    params = next(p for s, p in db.statements if "INSERT INTO quotation_status_history" in s)
    return {c["field"]: c for c in json.loads(params["changes"])}


def test_draft_deposit_to_zero_drops_the_refund_clause(monkeypatch):
    db = _patch(monkeypatch, {"security_deposit": 0})
    saved = json.loads(_column_update(db)["v_scope_json"])
    assert len(saved) == 24 and not any(REFUND in c["text"].lower() for c in saved)
    assert "scope_clauses" in _history_changes(db)


def test_draft_scope_edit_is_saved_and_recorded(monkeypatch):
    db = _patch(monkeypatch, {"scope_clauses": [{"text": "Only clause"}]})
    assert json.loads(_column_update(db)["v_scope_json"]) == [{"text": "Only clause"}]
    change = _history_changes(db)["scope_clauses"]
    assert change["new"] == [{"text": "Only clause"}] and len(change["old"]) == 25


def test_draft_item_change_does_not_regenerate_the_saved_scope(monkeypatch):
    items = [{"description": "Amplifier", "product_id": P_AMP, "quantity": 1, "rate": 10}]
    db = _patch(monkeypatch, {"items": items})
    assert not any("scope_json" in s for s, _ in db.statements if s.startswith("UPDATE quotations SET"))


def test_revision_copies_the_scope_snapshot_even_after_the_defaults_change(monkeypatch):
    stored = [{"text": "Old wording for “Acme”.",
               "damage_table": [{"sr": 1, "description": "PTT Switch for Walkie-talkie", "rate": "300"}]}]
    sent = _draft(status="Sent", subject="s", requirement=None, scope_clauses=stored, scope_subtitle="RENTAL EQUIPMENT")
    monkeypatch.setattr(scope, "RENTAL_SCOPE_TEXT", ["Changed default"])
    monkeypatch.setattr(scope, "DAMAGE_TABLE_ROWS", [])
    db = ScopeDB()
    monkeypatch.setattr(quotation_service, "get_quotation",
                        lambda d, qid: sent if qid == QID else {"quotation_id": qid})
    quotation_service.create_revision(db, QID, SALES, "price")
    params = next(p for s, p in db.statements if "INSERT INTO quotations" in s)
    assert json.loads(params["scope"]) == stored
    assert params["scope_subtitle"] == "RENTAL EQUIPMENT"


def test_read_normalizes_legacy_string_clauses():
    class Row(ScopeDB):
        def execute(self, statement, params=None):
            sql = str(statement)
            if sql.startswith("SELECT * FROM quotations"):
                return FakeResult([{"quotation_id": QID, "quotation_number": "QT-1", "revision": 1,
                                    "scope_json": ["Legacy clause"], "terms_json": [], "attendees": []}])
            return super().execute(statement, params)
    assert quotation_service._fetch(Row(), QID)["scope_clauses"] == [{"text": "Legacy clause"}]


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------

def _pdf_quote(scope_clauses, subtitle="RENTAL EQUIPMENT", items=None):
    return {"quotation_id": QID, "quotation_number": "QT-1", "category": "Rental", "subject": "Radios",
            "requirement": "Radios", "company_name": "Acme <Builders>", "customer_company": "Acme <Builders>",
            "customer_name": "Ravi", "items": items or [
                {"description": "Kenwood NX-3220", "quantity": 2, "rate": 100, "duration": 1, "unit": "Nos"}],
            "subtotal": 200, "freight": 0, "taxable_amount": 200, "tax_amount": 36, "tax_percent": 18,
            "tax_type": "CGST/SGST", "total": 236, "total_basic_amount": 200, "security_deposit": 0,
            "terms": [], "master_terms_snapshot": [], "body_paragraphs": [], "revision_number": 1,
            "scope_clauses": scope_clauses, "scope_subtitle": subtitle}


def _rendered_html(monkeypatch, quote):
    from app.modules.quotations import pdf_service

    captured = {}

    class Page:
        def set_content(self, html, wait_until=None):
            captured["html"] = html

        def pdf(self, **kwargs):
            return b"%PDF-fake"

    class Browser:
        def new_page(self):
            return Page()

        def close(self):
            pass

    class Playwright:
        chromium = type("C", (), {"launch": staticmethod(lambda: Browser())})

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(pdf_service, "get_quotation", lambda qid: dict(quote))
    monkeypatch.setattr(pdf_service, "sync_playwright", lambda: Playwright())
    assert pdf_service.generate_quotation_pdf(QID).getvalue() == b"%PDF-fake"
    return captured["html"]


def test_pdf_renders_the_scope_page_with_subtitle_clauses_and_damage_table(monkeypatch):
    stored = scope.default_rental_clauses("Acme <Builders>")
    stored[12]["damage_table"] = scope.damage_rows_for({"walkie_talkie"})
    html = _rendered_html(monkeypatch, _pdf_quote(stored))
    section = html[html.index('<section class="scope-section">'):]
    assert '<h3 class="scope-title">General Guidelines / Scope of Work</h3>' in section
    assert '<p class="scope-subtitle">(For Rental equipment)</p>' in section
    assert section.count("<li>") >= 24
    # Customer and "The User" are bold in clause 1, and the text is escaped.
    assert "<strong>“Acme &lt;Builders&gt;”</strong>" in section
    assert "<strong>“The User”</strong>" in section
    table = section[section.index('<table class="damage-table">'):section.index("</table>")]
    assert table.count("<th>Description</th>") == 2  # two-column layout
    assert table.count("<tr>") == 1 + 8  # header + ceil(15 / 2) rows
    assert "Full Damaged Walkie-talkie due to water seepage/ mis-handling" in table
    assert "Base Station" not in table
    assert scope.TABLE_NOTE.replace("&", "&amp;") in section


def test_pdf_uses_the_saved_scope_not_the_defaults(monkeypatch):
    stored = [{"text": "Custom clause only."}]
    html = _rendered_html(monkeypatch, _pdf_quote(stored, items=[
        {"description": "Base station", "quantity": 1, "rate": 100, "duration": 1}]))
    section = html[html.index('<section class="scope-section">'):]
    assert "Custom clause only." in section
    assert "damage-table" not in section and "Jurisdiction" not in section


def test_pdf_without_scope_has_no_scope_page(monkeypatch):
    html = _rendered_html(monkeypatch, {**_pdf_quote([], subtitle=None), "category": "Outright Sale"})
    assert 'class="scope-section"' not in html


def test_real_pdf_gets_an_extra_page_for_the_scope(monkeypatch):
    """Renders with headless Chromium when it is installed; skipped otherwise."""
    from app.modules.quotations import pdf_service

    try:
        with pdf_service.sync_playwright() as p:
            p.chromium.launch().close()
    except Exception as exc:  # pragma: no cover - depends on the machine
        pytest.skip(f"Chromium not available: {exc}")

    def pages(quote):
        monkeypatch.setattr(pdf_service, "get_quotation", lambda qid: dict(quote))
        data = pdf_service.generate_quotation_pdf(QID).getvalue()
        assert data.startswith(b"%PDF")
        return len(re.findall(rb"/Type\s*/Page[^s]", data))

    stored = scope.default_rental_clauses("Acme")
    stored[12]["damage_table"] = scope.damage_rows_for({"walkie_talkie", "base_station"})
    assert pages(_pdf_quote(stored)) > pages({**_pdf_quote([], subtitle=None), "category": "Outright Sale"})


# ---------------------------------------------------------------------------
# POST /quotations/scope-preview
# ---------------------------------------------------------------------------

def test_scope_preview_endpoint(client_as, monkeypatch):
    db = ScopeDB()
    from app.db.session import get_db
    from app.main import app
    client = client_as("Sales")
    app.dependency_overrides[get_db] = lambda: db
    body = {"enquiry_id": ENQ, "category": "Rental", "security_deposit": 0,
            "items": [{"description": "Amp", "product_id": P_AMP}]}
    res = client.post(f"{API}/quotations/scope-preview", json=body)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["subtitle"] == "RENTAL EQUIPMENT"
    assert data["clauses"][0]["text"] == FIRST_CLAUSE and len(data["clauses"]) == 24
    assert _sr(data["clauses"]) == ALL_SR
    assert db.commits == 0

    res = client.post(f"{API}/quotations/scope-preview", json={**body, "category": "Outright Sale"})
    assert res.json() == {"subtitle": "Outright Sale", "clauses": []}


def test_scope_preview_hides_other_sales_users_enquiries(client_as):
    from app.db.session import get_db
    from app.main import app
    client = client_as("Sales")
    app.dependency_overrides[get_db] = lambda: ScopeDB({**ENQUIRY, "created_by_user_id": "someone-else"})
    res = client.post(f"{API}/quotations/scope-preview", json={"enquiry_id": ENQ, "category": "Rental"})
    assert res.status_code == 404


def test_scope_preview_is_for_quotation_writers_only(client_as):
    res = client_as("Accounts").post(f"{API}/quotations/scope-preview", json={"enquiry_id": ENQ, "category": "Rental"})
    assert res.status_code == 403
