"""Phase 3 / DD-011: quotation terms engine, snapshot immutability, Admin-only masters, F23."""
import json
import re
from pathlib import Path

import pytest

from app.main import app
from app.modules.quotation_terms import engine
from app.modules.quotations import service as quotation_service
from app.modules.quotations.schemas import QuotationCreate, QuotationDraftUpdate
from tests.conftest import FakeDB, FakeResult

API = "/api/v1"
QID = "c3000000-0000-4000-8000-000000000001"
ENQ = "e3000000-0000-4000-8000-000000000001"
TERM_ID = "d3000000-0000-4000-8000-000000000001"
SALES = {"user_id": "00000000-0000-0000-0000-000000000001", "role": "Sales", "name": "S"}

ALL_FLAGS = engine.APPLICABILITY_COLUMNS


def clause(name, text, order, *flags, active=True):
    return {"term_id": name, "term_name": name, "term_text": text, "display_order": order,
            "is_active": active, **{f: f in flags for f in ALL_FLAGS}}


MASTER = [
    clause("Delivery", "Delivery within 4 weeks.", 10, "applicable_outright_sale"),
    clause("Warranty", "Warranty 12 months.", 20, "applicable_outright_sale", "applicable_camc"),
    clause("Rent", "Rent is payable monthly.", 10, "applicable_rental"),
    clause("Licence", "WPC licence by customer.", 5, "applicable_airtime_frequency", "applicable_rental"),
    clause("AMC", "Visits once a quarter.", 10, "applicable_camc", "applicable_namc"),
    clause("Old", "Withdrawn clause.", 1, *ALL_FLAGS, active=False),
]


class MasterDB(FakeDB):
    """Answers master-term queries by applying the SQL's applicability column to MASTER."""

    def __init__(self, master=MASTER, enquiry=None):
        super().__init__()
        self.master = master
        self.enquiry = enquiry

    def execute(self, statement, params=None):
        sql, params = str(statement), params or {}
        self.statements.append((sql, params))
        if "FROM master_quotation_terms" in sql and "applicable_" in sql:
            field = re.search(r"AND (applicable_\w+) IS TRUE", sql).group(1)
            rows = [r for r in self.master if r["is_active"] and r[field]]
            return FakeResult(sorted(rows, key=lambda r: (r["display_order"], r["term_name"])))
        if "FROM sales_enquiries" in sql and self.enquiry:
            return FakeResult([self.enquiry])
        return FakeResult()

    def master_queries(self):
        return [s for s, _ in self.statements if "master_quotation_terms" in s]


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("category, expected", [
    # 6d: an Outright Sale part without a Payment choice ends with "Payment: Advance.".
    ("Outright Sale", ["Delivery within 4 weeks.", "Warranty 12 months.", "Payment: Advance."]),
    ("Rental", ["WPC licence by customer.", "Rent is payable monthly."]),
    ("Airtime/Frequency", ["WPC licence by customer."]),
    ("CAMC", ["Visits once a quarter.", "Warranty 12 months."]),
    ("NAMC", ["Visits once a quarter."]),
])
def test_engine_matches_active_clauses_per_sale_type(category, expected):
    terms = engine.build_quotation_terms(MasterDB(), category)
    assert [t["text"] for t in terms] == expected
    assert [t["sequence"] for t in terms] == list(range(1, len(expected) + 1))
    assert all(t["source"] == ("payment" if t["text"].startswith("Payment:") else "master") for t in terms)


def test_engine_query_filters_active_and_sale_type():
    db = MasterDB()
    engine.build_quotation_terms(db, "Rental")
    (sql,) = db.master_queries()
    assert "is_active IS TRUE" in sql and "applicable_rental IS TRUE" in sql
    assert "ORDER BY display_order ASC, term_name ASC" in sql


def test_unknown_category_returns_nothing_without_query():
    db = MasterDB()
    assert engine.build_quotation_terms(db, "Something else") == []
    assert db.master_queries() == []


def test_order_is_display_order_then_name():
    rows = [clause("b", "B.", 2), clause("a", "A.", 2), clause("z", "Z.", 1)]
    assert [t["text"] for t in engine.combine_terms(rows)] == ["Z.", "A.", "B."]


def test_duplicates_removed_by_normalized_text():
    rows = [clause("a", "Delivery  within\n4 weeks.", 1), clause("b", "delivery within 4 WEEKS.", 2),
            clause("c", "Other.", 3)]
    assert [t["text"] for t in engine.combine_terms(rows)] == ["Delivery  within\n4 weeks.", "Other."]


def test_payment_then_billing_appended_with_one_label():
    terms = engine.combine_terms([clause("a", "A.", 1)], "payment: Advance;", "End of Month")
    assert [t["text"] for t in terms] == ["A.", "Payment: Advance.", "Billing: End of Month."]
    assert [t["source"] for t in terms] == ["master", "payment", "billing"]


def test_payment_clause_already_in_master_is_not_repeated():
    terms = engine.combine_terms([clause("p", "Payment: Advance.", 1)], "Advance", None)
    assert [t["text"] for t in terms] == ["Payment: Advance."]


def test_snapshot_marks_edited_lines_custom():
    generated = engine.combine_terms([clause("a", "A.", 1)], "Advance")
    snap = engine.snapshot_for(["A.", "My own line.", "Payment: Advance."], "Rental", "Advance", None, generated)
    assert [t["source"] for t in snap["terms"]] == ["master", "custom", "payment"]
    assert snap["category"] == "Rental" and snap["payment_terms"] == "Advance"


# ---------------------------------------------------------------------------
# Snapshot on create / revision / read
# ---------------------------------------------------------------------------

def _create(db, monkeypatch, **extra):
    monkeypatch.setattr(quotation_service, "sync_enquiry_status", lambda *a, **k: None)
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: {"quotation_id": qid})
    payload = QuotationCreate(enquiry_id=ENQ, category="Rental", subject="Radios",
                              items=[{"description": "K90", "quantity": 1, "rate": 10}], **extra)
    quotation_service.create_quotation(db, payload, SALES)
    return next(p for s, p in db.statements if "INSERT INTO quotations" in s)


ENQUIRY = {"enquiry_id": ENQ, "status": "New", "created_by_user_id": SALES["user_id"],
           "assigned_to_user_id": None, "company_name": "Acme"}


def test_create_without_terms_fills_from_master_and_snapshots(monkeypatch):
    db = MasterDB(enquiry=ENQUIRY)
    params = _create(db, monkeypatch, payment_terms=" Advance ", billing_terms="End of Month")
    expected = ["WPC licence by customer.", "Rent is payable monthly.",
                "Payment: Advance.", "Billing: End of Month."]
    assert json.loads(params["terms"]) == expected
    assert params["payment_terms"] == "Advance" and params["billing_terms"] == "End of Month"
    snapshot = json.loads(params["snapshot"])
    assert [t["text"] for t in snapshot["terms"]] == expected
    assert [t["sequence"] for t in snapshot["terms"]] == [1, 2, 3, 4]


def test_create_with_edited_terms_stores_them_as_sent(monkeypatch):
    db = MasterDB(enquiry=ENQUIRY)
    params = _create(db, monkeypatch, terms=["Rent is payable monthly.", "  Special clause. ", ""])
    assert json.loads(params["terms"]) == ["Rent is payable monthly.", "Special clause."]
    sources = [t["source"] for t in json.loads(params["snapshot"])["terms"]]
    assert sources == ["master", "custom"]


def _sent_quote():
    snapshot = {"category": "Rental", "terms": [{"sequence": 1, "text": "Old wording.", "source": "master"}]}
    return {"quotation_id": QID, "quotation_number": "QT-1", "enquiry_id": ENQ, "status": "Sent",
            "category": "Rental", "subject": "s", "requirement": None, "validity_days": 30,
            "tax_percent": 18, "tax_type": "GST", "freight": 0, "security_deposit": 0, "subtotal": 0,
            "taxable_amount": 0, "tax_amount": 0, "total_amount": 0, "items": [], "scope_clauses": [],
            "terms": ["Old wording."], "payment_terms": "Advance", "billing_terms": None,
            "master_terms_snapshot": snapshot}


def test_revision_copies_snapshot_without_reading_master(monkeypatch):
    db = MasterDB(master=[clause("Rent", "New wording.", 1, "applicable_rental")])
    monkeypatch.setattr(quotation_service, "get_quotation",
                        lambda d, qid: _sent_quote() if qid == QID else {"quotation_id": qid})
    quotation_service.create_revision(db, QID, SALES, "price")
    params = next(p for s, p in db.statements if "INSERT INTO quotations" in s)
    assert json.loads(params["terms"]) == ["Old wording."]
    assert json.loads(params["snapshot"]) == _sent_quote()["master_terms_snapshot"]
    assert params["payment_terms"] == "Advance"
    assert db.master_queries() == []


def test_reading_a_quotation_never_reads_master():
    class RowDB(MasterDB):
        def execute(self, statement, params=None):
            result = super().execute(statement, params)
            if "SELECT * FROM quotations" in str(statement):
                return FakeResult([{"quotation_id": QID, "quotation_number": "QT-1", "revision": 1,
                                    "terms_json": '["Old wording."]', "master_terms_snapshot": None}])
            return result

    db = RowDB()
    quote = quotation_service.get_quotation(db, QID)
    assert quote["terms"] == ["Old wording."]
    assert db.master_queries() == []


# ---------------------------------------------------------------------------
# F23: draft edits in the history
# ---------------------------------------------------------------------------

def _draft():
    return {"quotation_id": QID, "quotation_number": "QT-1", "enquiry_id": ENQ, "status": "Draft",
            "category": "Rental", "is_latest_revision": True, "validity_days": 30,
            "items": [{"description": "K90", "product_id": None, "quantity": 2, "unit": "Nos",
                       "rate": 100, "rate_unit": None, "duration": 1}],
            "freight": 0, "tax_percent": 18, "security_deposit": 0, "subtotal": 200,
            "taxable_amount": 200, "tax_amount": 36, "total_amount": 236,
            "terms": ["A."], "payment_terms": None, "billing_terms": None,
            "master_terms_snapshot": {"terms": [{"sequence": 1, "text": "A.", "source": "master"}]}}


def _edit(monkeypatch, **fields):
    db = MasterDB()
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: _draft())
    quotation_service.update_draft(db, QID, QuotationDraftUpdate(**fields), SALES)
    return db


def _history_rows(db):
    return [p for s, p in db.statements if "INSERT INTO quotation_status_history" in s]


def test_draft_edit_records_changed_fields_with_old_and_new(monkeypatch):
    db = _edit(monkeypatch, validity_days=45,
               items=[{"description": "K90", "quantity": 2, "rate": 150}])
    (row,) = _history_rows(db)
    changes = {c["field"]: c for c in json.loads(row["changes"])}
    assert row["old"] == "Draft" and row["new"] == "Draft" and row["uid"] == SALES["user_id"]
    assert changes["validity_days"]["old"] == "30" and changes["validity_days"]["new"] == "45"
    assert changes["items"]["old"][0]["rate"] == "100" and changes["items"]["new"][0]["rate"] == "150"
    assert changes["total_amount"] == {"field": "total_amount", "old": "236", "new": "354"}
    assert row["notes"].startswith("Draft edited: validity_days, items")


def test_draft_edit_of_terms_updates_snapshot_and_history(monkeypatch):
    db = _edit(monkeypatch, terms=["A.", "Payment: Advance."], payment_terms="Advance")
    update = next(p for s, p in db.statements if "master_terms_snapshot=CAST" in s)
    snapshot = json.loads(update["v_snapshot"])
    assert [t["source"] for t in snapshot["terms"]] == ["master", "custom"]
    assert snapshot["payment_terms"] == "Advance"
    fields = [c["field"] for c in json.loads(_history_rows(db)[0]["changes"])]
    assert fields == ["payment_terms", "terms"]
    assert db.master_queries() == []


def test_unchanged_draft_save_writes_no_history(monkeypatch):
    db = _edit(monkeypatch, validity_days=30,
               items=[{"description": "K90", "quantity": "2.00", "rate": "100.00"}])
    assert _history_rows(db) == []


# ---------------------------------------------------------------------------
# PDF uses the saved list, numbered
# ---------------------------------------------------------------------------

def test_pdf_numbers_saved_terms():
    pdf = pytest.importorskip("app.modules.quotations.pdf_service")
    html = pdf._render_master_terms_snapshot(["A.", "Payment: Advance.", "Billing: End of Month."])
    assert html == "<ol><li>A.</li><li>Payment: Advance.</li><li>Billing: End of Month.</li></ol>"


def test_pdf_adapter_passes_saved_terms_not_master(monkeypatch):
    pdf = pytest.importorskip("app.modules.quotations.pdf_service")
    db = MasterDB()
    monkeypatch.setattr(pdf, "SessionLocal", lambda: db)
    monkeypatch.setattr(pdf, "_get_quote", lambda d, qid: {**_sent_quote(), "items": []})
    quote = pdf.get_quotation(QID)
    assert quote["master_terms_snapshot"] == ["Old wording."]
    assert quote["payment_terms"] == "Advance"
    assert db.master_queries() == []


# ---------------------------------------------------------------------------
# RBAC: Admin-only masters, no hard delete
# ---------------------------------------------------------------------------

MASTER_BODY = {"term_name": "Delivery", "term_text": "Delivery within 4 weeks.", "applicable_rental": True}
OPTION_BODY = {"term_type": "Payment", "term_value": "Advance"}
ADMIN_ONLY = [
    ("get", "/quotation-terms/master", None),
    ("post", "/quotation-terms/master", MASTER_BODY),
    ("put", f"/quotation-terms/master/{TERM_ID}", MASTER_BODY),
    ("post", f"/quotation-terms/master/{TERM_ID}/activate", None),
    ("post", f"/quotation-terms/master/{TERM_ID}/deactivate", None),
    ("get", f"/quotation-terms/master/{TERM_ID}/history", None),
    ("post", "/quotation-terms/options", OPTION_BODY),
    ("put", f"/quotation-terms/options/{TERM_ID}", OPTION_BODY),
    ("post", f"/quotation-terms/options/{TERM_ID}/activate", None),
    ("post", f"/quotation-terms/options/{TERM_ID}/deactivate", None),
]


@pytest.mark.parametrize("role", ["Sales", "Sales Manager", "SDE", "Store Manager", "Accounts"])
@pytest.mark.parametrize("method, path, body", ADMIN_ONLY)
def test_master_and_option_management_is_admin_only(client_as, fake_db, role, method, path, body):
    client = client_as(role)
    response = client.request(method.upper(), API + path, json=body)
    assert response.status_code == 403, response.text
    assert fake_db.statements == [] and fake_db.commits == 0


def test_admin_creates_master_term_with_audit(client_as, fake_db):
    response = client_as("Admin").post(f"{API}/quotation-terms/master", json=MASTER_BODY)
    assert response.status_code == 201, response.text
    insert = next(p for s, p in fake_db.statements if "INSERT INTO master_quotation_terms" in s)
    assert insert["applicable_rental"] is True and insert["is_active"] is True
    audit = next(p for s, p in fake_db.statements if "INSERT INTO quotation_terms_audit" in s)
    assert audit["entity"] == "master" and audit["action"] == "created"
    assert fake_db.commits == 1


def test_admin_deactivates_option_with_audit(client_as, monkeypatch, fake_db):
    from app.modules.quotation_terms import service as terms_service
    row = {"option_id": TERM_ID, "term_type": "Payment", "term_value": "Advance", "is_active": True}
    monkeypatch.setattr(terms_service, "_fetch", lambda db, entity, rid: dict(row))
    response = client_as("Admin").post(f"{API}/quotation-terms/options/{TERM_ID}/deactivate")
    assert response.status_code == 200, response.text
    update = next(p for s, p in fake_db.statements if "UPDATE quotation_term_options" in s)
    assert update["is_active"] is False
    audit = next(p for s, p in fake_db.statements if "INSERT INTO quotation_terms_audit" in s)
    assert audit["action"] == "deactivated" and json.loads(audit["before"]) == {"is_active": True}
    assert not any("DELETE" in s for s, _ in fake_db.statements)


def test_master_update_of_unknown_term_is_404(client_as):
    response = client_as("Admin").put(f"{API}/quotation-terms/master/{TERM_ID}", json=MASTER_BODY)
    assert response.status_code == 404


def test_no_delete_routes_exist():
    for route in app.routes:
        if getattr(route, "path", "").startswith(API + "/quotation-terms"):
            assert "DELETE" not in route.methods


@pytest.mark.parametrize("role", ["Sales", "Sales Manager", "SDE", "Admin"])
def test_quotation_roles_read_active_options_and_preview(client_as, fake_db, role):
    client = client_as(role)
    assert client.get(f"{API}/quotation-terms/options?active_only=false").status_code == 200
    option_sql = next(s for s, _ in fake_db.statements if "FROM quotation_term_options" in s)
    assert ("is_active IS TRUE" in option_sql) == (role != "Admin")
    response = client.post(f"{API}/quotation-terms/preview",
                           json={"category": "Rental", "payment_terms": "Advance"})
    assert response.status_code == 200, response.text
    assert response.json() == [{"name": "Payment Terms", "text": "Payment: Advance.",
                                "source": "payment", "sequence": 1}]


@pytest.mark.parametrize("role", ["Order / Store", "Store Team", "Store Manager"])
def test_store_roles_cannot_read_options(client_as, role):
    assert client_as(role).get(f"{API}/quotation-terms/options").status_code == 403


# ---------------------------------------------------------------------------
# Migration 017 is additive only
# ---------------------------------------------------------------------------

def test_migration_017_is_idempotent_and_never_drops():
    sql = (Path(__file__).resolve().parents[1] / "migrations" / "017_quotation_terms.sql").read_text(encoding="utf-8")
    body = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
    assert not re.search(r"\b(DROP|TRUNCATE|DELETE|RENAME)\b", body, re.I)
    for statement in filter(None, (s.strip() for s in body.split(";"))):
        assert ("IF NOT EXISTS" in statement) or statement.startswith("INSERT INTO quotation_term_options")
    assert body.count("WHERE NOT EXISTS") == 1
    assert body.count("::uuid, 'Payment'") == 6 and body.count("::uuid, 'Billing'") == 8
