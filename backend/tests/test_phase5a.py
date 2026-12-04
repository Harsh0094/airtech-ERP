"""Phase 5a (DD-014): user mobile / tel, HSN / SAC on products, quotation sender snapshot,
closing block and email signature."""
import io
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from app.db.session import get_db
from app.main import app
from app.modules.products import service as product_service
from app.modules.quotations import letter
from app.modules.quotations import service as quotation_service
from app.modules.quotations.schemas import QuotationCreate
from tests.conftest import FakeDB, FakeResult
from tests.test_products import CatalogDB, upload, xlsx
from tests.test_quotation_scope import ENQ, ScopeDB, _pdf_quote, _rendered_html

API = "/api/v1"
ME = "00000000-0000-0000-0000-000000000001"
OTHER = "00000000-0000-0000-0000-000000000002"
MIGRATION = Path(__file__).resolve().parents[1] / "migrations" / "019_hsn_sac_user_phones.sql"


class UsersDB(FakeDB):
    """Answers get_user_by_id from an in-memory users table."""

    def __init__(self):
        super().__init__()
        self.users = {
            ME: {"user_id": ME, "name": "Prince Bajwa", "email": "p@example.test", "role": "Sales",
                 "status": "Active", "mobile": None, "tel": None},
            OTHER: {"user_id": OTHER, "name": "Asha", "email": "a@example.test", "role": "Sales",
                    "status": "Active", "mobile": "9000000000", "tel": None},
        }

    def execute(self, statement, params=None):
        sql, params = str(statement), params or {}
        self.statements.append((sql, params))
        if "FROM users" in sql and "WHERE user_id = :user_id" in sql:
            row = self.users.get(params["user_id"])
            return FakeResult([row] if row else [])
        return FakeResult()

    def sql(self, fragment):
        return [(s, p) for s, p in self.statements if fragment in s]


@pytest.fixture
def users(client_as):
    db = UsersDB()

    def make(role):
        client = client_as(role)
        app.dependency_overrides[get_db] = lambda: db
        return client

    make.db = db
    return make


# ---------------------------------------------------------------------------
# User contact numbers
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("role", ["Sales", "Accounts", "Store Manager", "Admin"])
def test_any_active_user_sets_their_own_mobile_and_tel(users, role):
    response = users(role).patch(f"{API}/auth/me", json={"mobile": " 8108100693 ", "tel": "+91 22 27895038 / 39"})
    assert response.status_code == 200, response.text
    assert response.json()["mobile"] == "8108100693"
    assert response.json()["tel"] == "+91 22 27895038 / 39"
    [(sql, params)] = users.db.sql("UPDATE users")
    assert params["id"] == ME and params["mobile"] == "8108100693"
    [(_, audit)] = users.db.sql("INSERT INTO user_profile_audit")
    assert json.loads(audit["before"]) == {"mobile": None, "tel": None}
    assert json.loads(audit["after"])["tel"] == "+91 22 27895038 / 39"
    assert users.db.commits == 1


def test_unchanged_contact_writes_nothing(users):
    response = users("Sales").patch(f"{API}/auth/me", json={"mobile": None})
    assert response.status_code == 200
    assert not users.db.sql("UPDATE users") and users.db.commits == 0


def test_me_cannot_change_name_or_role(users):
    assert users("Sales").patch(f"{API}/auth/me", json={"role": "Admin"}).status_code == 422


def test_admin_updates_another_users_contact(users):
    response = users("Admin").patch(f"{API}/auth/users/{OTHER}", json={"mobile": ""})
    assert response.status_code == 200, response.text
    assert response.json()["mobile"] is None  # blank clears
    [(_, params)] = users.db.sql("UPDATE users")
    assert params["id"] == OTHER and params["mobile"] is None


@pytest.mark.parametrize("role", ["Sales", "Sales Manager", "SDE", "Store Manager"])
def test_only_admin_updates_other_users(users, role):
    assert users(role).patch(f"{API}/auth/users/{OTHER}", json={"tel": "1"}).status_code == 403


def test_admin_update_unknown_user_404(users):
    missing = "00000000-0000-0000-0000-0000000000ff"
    assert users("Admin").patch(f"{API}/auth/users/{missing}", json={"tel": "1"}).status_code == 404


# ---------------------------------------------------------------------------
# HSN / SAC on the product master
# ---------------------------------------------------------------------------

@pytest.fixture
def catalog(client_as):
    db = CatalogDB()

    def make(role):
        client = client_as(role)
        app.dependency_overrides[get_db] = lambda: db
        return client

    make.db = db
    return make


def test_create_and_update_store_hsn_and_sac(catalog):
    from tests.test_products import BASE, PRODUCT, VALID

    client = catalog("Store Manager")
    created = client.post(BASE, json={**VALID, "hsn_code": "85176290", "sac_code": "997316"})
    assert created.status_code == 201, created.text
    assert created.json()["hsn_code"] == "85176290" and created.json()["sac_code"] == "997316"
    [(_, insert)] = catalog.db.sql("INSERT INTO products")
    assert insert["hsn_code"] == "85176290"
    updated = client.patch(f"{BASE}/{PRODUCT}", json={"sac_code": "998716"})
    assert updated.status_code == 200, updated.text
    [(update_sql, update)] = catalog.db.sql("UPDATE products")
    assert "sac_code = :sac_code" in update_sql and update["sac_code"] == "998716"


def test_excel_import_and_export_carry_hsn_and_sac(catalog):
    columns = product_service.COLUMNS
    # DD-019: the daily rental price is appended after them.
    assert columns[-3:] == ["hsn_code", "sac_code", "rental_price_daily"]
    row = ["Handset", "Kenwood", "K90T", "Kenwood K90T", None, None, 12500, None, None, None, "Yes",
           "85176290", "997316"]
    result = upload(catalog("Store Manager"), xlsx([row]), dry_run=False).json()
    assert result["saved"], result
    [(_, insert)] = catalog.db.sql("INSERT INTO products")
    assert insert["hsn_code"] == "85176290" and insert["sac_code"] == "997316"

    catalog.db.products[0].update({"hsn_code": "85442010", "sac_code": None})
    response = catalog("Admin").get("/api/v1/products/export")
    rows = list(load_workbook(io.BytesIO(response.content)).active.iter_rows(values_only=True))
    assert rows[0][-3:-1] == ("hsn_code", "sac_code") and rows[1][-3:-1] == ("85442010", None)


def test_import_accepts_hsn_and_sac_header_aliases():
    assert product_service._header_key("HSN") == "hsn_code"
    assert product_service._header_key("SAC Code") == "sac_code"


def test_import_rejects_overlong_codes():
    values, errors = product_service.validate_row(
        {"category": "Handset", "brand": "K", "model_number": "M", "name": "N", "hsn_code": "1" * 21},
        {"handset": {"category_id": "x", "name": "Handset"}})
    assert errors == ["hsn_code must be at most 20 characters"]


# ---------------------------------------------------------------------------
# Quotation sender snapshot, closing block and email signature
# ---------------------------------------------------------------------------

SENDER = {"user_id": ME, "role": "Sales", "name": "Prince Bajwa", "mobile": "8108100693",
          "tel": "+91 22 27895038 / 39"}


def test_create_snapshots_the_sender(monkeypatch):
    db = ScopeDB()
    db.enquiry = {**db.enquiry, "created_by_user_id": ME}
    monkeypatch.setattr(quotation_service, "sync_enquiry_status", lambda *a, **k: None)
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: {"quotation_id": qid})
    payload = QuotationCreate(enquiry_id=ENQ, category="Outright Sale", subject="Radios",
                              items=[{"description": "Radio", "quantity": 1, "rate": 10}])
    quotation_service.create_quotation(db, payload, SENDER)
    params = next(p for s, p in db.statements if "INSERT INTO quotations" in s)
    assert (params["sender_name"], params["sender_mobile"], params["sender_tel"]) == (
        "Prince Bajwa", "8108100693", "+91 22 27895038 / 39")


def test_draft_save_refreshes_the_sender_only_for_the_creator():
    # Phase 6a: see test_phase6a.py for the saver parameters.
    sql = quotation_service._REFRESH_SENDER
    assert sql.count("WHEN CAST(created_by_user_id AS TEXT)=:saver_id") == 3
    assert "ELSE sender_name END" in sql and "ELSE sender_mobile END" in sql and "ELSE sender_tel END" in sql


def test_pdf_prints_the_closing_block_of_the_formats(monkeypatch):
    quote = {**_pdf_quote([]), "sender_name": "Prince Bajwa", "sender_mobile": "8108100693",
             "sender_tel": "+91 22 27895038 / 39"}
    html = _rendered_html(monkeypatch, quote)
    closing = html[html.index('<section class="closing">'):]
    assert "Thanking &amp; assuring you of our best attention and services at all time, we remain." in closing
    assert "<strong>Airtech Solutions India Private Limited.</strong>" in closing
    assert "<strong>Prince Bajwa</strong>" in closing
    assert "Mob. No: 8108100693" in closing and "Tel No. +91 22 27895038 / 39" in closing


def test_email_signature_matches_the_closing_block():
    body = letter.default_email_body("Mr. Joshi", [], "radios", "Prince Bajwa", "8108100693", "+91 22 2789")
    assert body.endswith(
        "Thanking & assuring you of our best attention and services at all time, we remain.\n\n"
        "With Regards,\nAirtech Solutions India Private Limited.\nPrince Bajwa\n"
        "Mob. No: 8108100693\nTel No. +91 22 2789")


def test_email_draft_uses_the_quotation_sender_snapshot(monkeypatch):
    monkeypatch.setattr(quotation_service, "_enquiry_row", lambda db, eid: {"email": "c@x.test"})
    q = {"enquiry_id": ENQ, "subject": "S", "requirement": "radios", "attendees": [],
         "quotation_number": "QT-1", "sender_name": "Prince Bajwa", "sender_mobile": "8108100693",
         "sender_tel": None}
    body = quotation_service.email_draft_defaults(FakeDB(), q, {"name": "Someone Else"})["body"]
    assert "Prince Bajwa\nMob. No: 8108100693" in body and "Someone Else" not in body
    # Older quotations without a snapshot (and no enquiry owner) fall back to the user sending it.
    legacy = quotation_service.email_draft_defaults(FakeDB(), {**q, "sender_name": None}, SENDER)["body"]
    assert legacy.endswith("Prince Bajwa\nMob. No: 8108100693\nTel No. +91 22 27895038 / 39")


def test_migration_019_only_adds():
    sql = MIGRATION.read_text(encoding="utf-8")
    for column in ("products ADD COLUMN IF NOT EXISTS hsn_code", "products ADD COLUMN IF NOT EXISTS sac_code",
                   "users ADD COLUMN IF NOT EXISTS mobile", "users ADD COLUMN IF NOT EXISTS tel",
                   "quotations ADD COLUMN IF NOT EXISTS sender_name"):
        assert column in sql
    assert "CREATE TABLE IF NOT EXISTS user_profile_audit" in sql
    assert "DROP" not in sql.upper() and "UPDATE " not in sql.upper()
