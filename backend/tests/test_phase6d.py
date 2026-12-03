"""Phase 6d fixes: letter attendees and intro, validity days, Outright default Payment,
Rental security deposit, the category deposit endpoint and the duplicate-product report."""
import importlib.util
import json
from decimal import Decimal
from pathlib import Path

import pytest

from app.db.session import get_db
from app.main import app
from app.modules.quotation_terms import engine
from app.modules.quotations import letter, parts
from app.modules.quotations import service as quotation_service
from app.modules.quotations.schemas import QuotationDraftUpdate, QuotationPartIn
from tests.conftest import FakeDB, FakeResult
from tests.test_quotation_parts import QID, _draft, _stored_part
from tests.test_quotation_scope import ENQ, ENQUIRY, P_AMP, P_BASE, P_HANDSET, SALES

API = "/api/v1"
BACKEND = Path(__file__).resolve().parents[1]

ADMIN_ID = "a6000000-0000-4000-8000-000000000001"
SALES_ID = SALES["user_id"]
OWNER_ID = "a6000000-0000-4000-8000-000000000002"
USERS = {
    ADMIN_ID: {"name": "Admin User", "role": "Admin", "status": "Active"},
    SALES_ID: {"name": "Prince Bajwa", "role": "Sales", "status": "Active"},
    OWNER_ID: {"name": "Ravi Kumar", "role": "Sales Manager", "status": "Active"},
}
CATEGORY_OF = {P_HANDSET: "Handset", P_BASE: "Base Station", P_AMP: "Amplifier"}
CATEGORY_DEPOSIT = {"Handset": 5000, "Base Station": 8000, "Amplifier": 10000}
VALIDITY_CLAUSE = "Validity: This offer is valid for 60days from the date of this offer."


class Db6d(FakeDB):
    """Answers users, the enquiry, product checks, deposit rates and master terms."""

    def __init__(self, enquiry=ENQUIRY, overrides=None, master=None):
        super().__init__()
        self.enquiry = enquiry
        self.overrides = overrides or {}
        self.master = master if master is not None else [
            {"term_id": "t1", "term_name": "Delivery", "term_text": "Delivery within 4 weeks.", "display_order": 1},
            {"term_id": "t2", "term_name": "Validity", "term_text": VALIDITY_CLAUSE, "display_order": 2},
        ]

    def execute(self, statement, params=None):
        sql, params = str(statement), params or {}
        self.statements.append((sql, params))
        if "FROM users" in sql and "ANY(:ids)" in sql:
            return FakeResult([{"user_id": i, **USERS[i]} for i in params["ids"] if i in USERS])
        if "FROM users" in sql:
            return FakeResult([{"user_id": i, "name": u["name"]} for i, u in USERS.items()
                               if "role <> 'Admin'" not in sql or u["role"] != "Admin"])
        if "JOIN product_categories" in sql:
            return FakeResult([{"product_id": i, "category": CATEGORY_OF[i],
                                "deposit_per_unit": self.overrides.get(i),
                                "category_deposit_per_unit": CATEGORY_DEPOSIT[CATEGORY_OF[i]]}
                               for i in params["ids"] if i in CATEGORY_OF])
        if "FROM products" in sql:
            return FakeResult([{"product_id": i} for i in params["ids"] if i in CATEGORY_OF])
        if "FROM master_quotation_terms" in sql:
            return FakeResult(self.master)
        if "FROM sales_enquiries" in sql and self.enquiry:
            return FakeResult([self.enquiry])
        return FakeResult()


def _use(db):
    app.dependency_overrides[get_db] = lambda: db


# ---------------------------------------------------------------------------
# 2. "discussion with …": never an Admin, default = the quotation sender
# ---------------------------------------------------------------------------

def test_attendee_options_leave_out_admin_users(client_as):
    client = client_as("Sales")
    db = Db6d()
    _use(db)
    response = client.get(f"{API}/quotations/attendee-options")
    assert response.status_code == 200
    assert "Admin User" not in [o["name"] for o in response.json()]
    assert any("role <> 'Admin'" in s for s, _ in db.statements)


def test_admin_is_never_printed_or_kept_as_attendee():
    db = Db6d()
    # Lists saved before 6d may hold an Admin: it is left out of the printed names.
    assert letter.attendee_names(db, [ADMIN_ID, OWNER_ID]) == ["Ravi Kumar"]
    # Saving drops the Admin (unknown ids are still a 422).
    assert letter.check_attendees(db, [ADMIN_ID, SALES_ID]) == [SALES_ID]


def test_default_attendee_is_the_sender_never_an_admin():
    db = Db6d()
    assert letter.default_attendee(db, {"user_id": SALES_ID, "role": "Sales"}, ENQUIRY) == SALES_ID
    # An Admin writing the quotation: the enquiry owner is the sender.
    enquiry = {**ENQUIRY, "assigned_to_user_id": OWNER_ID}
    assert letter.default_attendee(db, {"user_id": ADMIN_ID, "role": "Admin"}, enquiry) == OWNER_ID
    assert letter.default_attendee(db, {"user_id": ADMIN_ID, "role": "Admin"}, ENQUIRY) is None


def test_body_without_attendees_names_the_sender():
    body = quotation_service.generate_body_text(Db6d(), ENQUIRY, [ADMIN_ID], "20 radios",
                                                user={"user_id": SALES_ID, "role": "Sales"})
    assert "your discussion with Prince Bajwa, regarding your requirement of 20 radios." in body
    assert "Admin User" not in body


def test_body_preview_returns_default_attendee_and_multi_part_wording(client_as):
    client = client_as("Sales")
    _use(Db6d())
    response = client.post(f"{API}/quotations/body-preview",
                           json={"enquiry_id": ENQ, "requirement": "Radios", "part_count": 2})
    assert response.status_code == 200
    data = response.json()
    assert data["default_attendee_id"] == SALES_ID
    assert "your discussion with Prince Bajwa" in data["body_text"]
    assert letter.SINGLE_PART_LEAD not in data["body_text"]


# ---------------------------------------------------------------------------
# 3. Multi-part intro
# ---------------------------------------------------------------------------

def test_multi_part_letter_drops_we_have_pleasure_single_part_keeps_it():
    single = letter.build_body_text("Mr. Joshi", ["Ravi"], "radios")
    multi = letter.build_body_text("Mr. Joshi", ["Ravi"], "radios", multi_part=True)
    assert single.endswith(letter.SINGLE_PART_LEAD)
    assert letter.SINGLE_PART_LEAD not in multi and multi.endswith("participate in your enquiry.")


def test_saved_body_prints_without_the_line_on_a_multi_part_quotation():
    saved = letter.build_body_text("Mr. Joshi", ["Ravi"], "radios")
    assert letter.printed_paragraphs(saved, multi_part=False)[-1] == letter.SINGLE_PART_LEAD
    assert letter.printed_paragraphs(saved, multi_part=True)[-1].endswith("participate in your enquiry.")
    # An edited body that does not end with the line prints unchanged.
    assert letter.printed_paragraphs("Dear Sir,\n\nCustom.", multi_part=True) == ["Dear Sir,", "Custom."]


def test_template_lead_in_for_several_parts_matches_the_formats():
    html = (BACKEND / "app" / "modules" / "quotations" / "templates" / "quotation.html").read_text(encoding="utf-8")
    assert "Further in continuation to your requirement, we are pleased to quote for:" in html


# ---------------------------------------------------------------------------
# 4 / 5. Validity days and the Outright default Payment
# ---------------------------------------------------------------------------

def test_validity_clause_follows_the_quotation_validity():
    terms = [VALIDITY_CLAUSE, "Validity of Offer: This offer is valid for 30days, from the date of this offer.",
             "Payment: Within 60 days from the date of submission of bill.", "This is invalid after 7 days."]
    assert engine.apply_validity(terms, 45) == [
        "Validity: This offer is valid for 45 days from the date of this offer.",
        "Validity of Offer: This offer is valid for 45 days, from the date of this offer.",
        "Payment: Within 60 days from the date of submission of bill.",
        "This is invalid after 7 days.",
    ]
    assert engine.apply_validity(terms, None) == terms


def _part(category, items, **extra):
    return quotation_service._part_specs([QuotationPartIn(category=category, items=items, **extra)])[0]


ORION_ITEMS = [
    {"description": "Rental Charges for Walkie-talkie", "product_id": P_HANDSET, "quantity": 50, "rate": 900, "duration": 12},
    {"description": "Rental Charges for Base Station", "product_id": P_BASE, "quantity": 1, "rate": 4500, "duration": 12},
    {"description": "Rental Charges for Amplifier", "product_id": P_AMP, "quantity": 2, "rate": 3000, "duration": 12},
]
ACCESSORY_ITEMS = [{"description": "Antenna for Amplifier", "quantity": 10, "rate": 4200}]


def test_outright_part_defaults_to_advance_printed_last_and_takes_validity_days():
    built = quotation_service._build_part(Db6d(), ENQUIRY, _part("Outright Sale", ACCESSORY_ITEMS), 1,
                                          multi=True, validity_days=45)
    assert built["payment_terms"] == "Advance"
    assert built["terms"] == ["Delivery within 4 weeks.",
                              "Validity: This offer is valid for 45 days from the date of this offer.",
                              "Payment: Advance."]
    assert [t["source"] for t in built["master_terms_snapshot"]["terms"]] == ["master", "master", "payment"]


def test_outright_part_keeps_a_chosen_payment_and_moves_it_last_in_edited_terms():
    spec = _part("Outright Sale", ACCESSORY_ITEMS, payment_terms="100% Advance for accessories",
                 terms=["Payment: 100% Advance for accessories.", "GST extra at actual.", VALIDITY_CLAUSE])
    built = quotation_service._build_part(Db6d(), ENQUIRY, spec, 1, validity_days=60)
    assert built["terms"] == ["GST extra at actual.",
                              "Validity: This offer is valid for 60 days from the date of this offer.",
                              "Payment: 100% Advance for accessories."]


def test_rental_part_payment_stays_where_it_was_and_validity_follows():
    spec = _part("Rental", ORION_ITEMS, payment_terms="Within 45 days",
                 terms=["Payment: Within 45 days.", "Validity of Offer: valid for 30days."])
    built = quotation_service._build_part(Db6d(), ENQUIRY, spec, 2, validity_days=15)
    assert built["payment_terms"] == "Within 45 days"
    assert built["terms"] == ["Payment: Within 45 days.", "Validity of Offer: valid for 15 days."]


def test_draft_edit_of_validity_days_rewrites_the_stored_validity_clause(monkeypatch):
    stored = _stored_part("d6000000-0000-4000-8000-00000000000a", 1,
                          {"category": "Outright Sale", "title": "Accessories", "items": ACCESSORY_ITEMS},
                          payment_terms="Advance")
    stored["terms"] = [VALIDITY_CLAUSE, "Payment: Advance."]
    old = {**_draft([stored]), "validity_days": 60}
    db = Db6d()
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: old)
    quotation_service.update_draft(db, QID, QuotationDraftUpdate(
        validity_days=30, parts=[{"part_id": stored["part_id"], "category": "Outright Sale",
                                  "title": "Accessories", "items": ACCESSORY_ITEMS}]), SALES)
    [inserted] = [p for s, p in db.statements if "INSERT INTO quotation_parts" in s]
    assert json.loads(inserted["terms"]) == [
        "Validity: This offer is valid for 30 days from the date of this offer.", "Payment: Advance."]


def test_pdf_prints_outright_payment_last_and_rental_terms_unchanged():
    from app.modules.quotations import pdf_service

    outright = pdf_service.part_terms_html(["Payment: Advance.", "Delivery.", "Billing: Monthly."], "Outright Sale")
    assert outright == "<ol><li>Delivery.</li><li>Billing: Monthly.</li><li>Payment: Advance.</li></ol>"
    rental = pdf_service.part_terms_html(["Billing: Monthly.", "Payment: Within 45 days.", "Clause."], "Rental")
    assert rental == "<ol><li>Clause.</li><li>Payment: Within 45 days.</li><li>Billing: Monthly.</li></ol>"


def test_terms_preview_takes_validity_days(client_as):
    client = client_as("Sales")
    _use(Db6d())
    response = client.post(f"{API}/quotation-terms/preview", json={"category": "Outright Sale", "validity_days": 20})
    assert response.status_code == 200
    assert [t["text"] for t in response.json()] == [
        "Delivery within 4 weeks.", "Validity: This offer is valid for 20 days from the date of this offer.",
        "Payment: Advance."]


# ---------------------------------------------------------------------------
# 7. Security deposit on Rental parts
# ---------------------------------------------------------------------------

def test_orion_deposit_is_qty_times_deposit_per_unit_with_no_gst_on_it():
    built = quotation_service._build_part(Db6d(), ENQUIRY, _part("Rental", ORION_ITEMS), 1)
    # 50 Handset x 5,000 + 1 Base Station x 8,000 + 2 Amplifier x 10,000
    assert built["deposit_computed"] == Decimal("278000.00")
    assert built["security_deposit"] == Decimal("278000.00") and built["deposit_overridden"] is False
    assert [i["deposit_per_unit"] for i in built["items"]] == [Decimal("5000.00"), Decimal("8000.00"), Decimal("10000.00")]
    # GST (CGST + SGST) is on the rental charges only: the same as with no deposit.
    subtotal = Decimal(50 * 900 * 12 + 4500 * 12 + 2 * 3000 * 12)
    assert built["taxable_amount"] == subtotal
    assert built["tax_amount"] == parts.money(subtotal * Decimal("0.18"))
    assert built["total_basic_amount"] == subtotal + Decimal("278000")
    assert built["total_amount"] == built["total_basic_amount"] + built["tax_amount"]
    assert parts.deposit_changed(built) is False


def test_a_product_override_beats_the_category_value():
    built = quotation_service._build_part(Db6d(overrides={P_AMP: 12000}), ENQUIRY, _part("Rental", ORION_ITEMS), 1)
    assert built["deposit_computed"] == Decimal("282000.00")


def test_sales_override_keeps_the_typed_deposit_tags_it_and_leaves_gst_alone():
    auto = quotation_service._build_part(Db6d(), ENQUIRY, _part("Rental", ORION_ITEMS), 1)
    built = quotation_service._build_part(Db6d(), ENQUIRY, _part(
        "Rental", ORION_ITEMS, security_deposit=200000, deposit_overridden=True), 1)
    assert built["security_deposit"] == Decimal("200000.00") and built["deposit_overridden"] is True
    assert built["deposit_computed"] == Decimal("278000.00")
    assert parts.deposit_changed(built) is True
    assert built["tax_amount"] == auto["tax_amount"]
    # Back to automatic: the flag off recomputes, whatever value is sent.
    reset = quotation_service._build_part(Db6d(), ENQUIRY, _part(
        "Rental", ORION_ITEMS, security_deposit=200000, deposit_overridden=False), 1)
    assert reset["security_deposit"] == Decimal("278000.00")
    # An API caller that sends a different value without the flag is treated as an override.
    legacy = quotation_service._build_part(Db6d(), ENQUIRY, _part("Rental", ORION_ITEMS, security_deposit=5000), 1)
    assert legacy["security_deposit"] == Decimal("5000.00") and legacy["deposit_overridden"] is True


def test_quantity_change_recalculates_from_the_line_snapshot():
    first = quotation_service._build_part(Db6d(), ENQUIRY, _part("Rental", ORION_ITEMS), 1)
    previous = {**first, "items": first["items"]}
    more = [dict(i) for i in ORION_ITEMS]
    more[0]["quantity"] = 60
    # The master changed since (Handset now 6,000): the snapshot of the saved line is kept.
    db = Db6d(overrides={P_HANDSET: 6000})
    built = quotation_service._build_part(db, ENQUIRY, _part("Rental", more, part_id=first["part_id"]), 1, previous)
    assert built["deposit_computed"] == Decimal("328000.00")  # 60 x 5,000 + 8,000 + 20,000
    # A product new to the part reads the master.
    fresh = quotation_service._build_part(db, ENQUIRY, _part("Rental", more), 1)
    assert fresh["deposit_computed"] == Decimal("388000.00")  # 60 x 6,000 + 8,000 + 20,000


def test_outright_part_has_no_deposit():
    items = [{**ORION_ITEMS[2], "duration": 1}]
    built = quotation_service._build_part(Db6d(), ENQUIRY, _part("Outright Sale", items, security_deposit=5000), 1)
    assert built["security_deposit"] == 0 and built["deposit_computed"] is None
    assert built["items"][0]["deposit_per_unit"] is None


def test_deposit_snapshot_and_flags_are_stored():
    built = quotation_service._build_part(Db6d(), ENQUIRY, _part("Rental", ORION_ITEMS), 1)
    db = FakeDB()
    quotation_service._insert_parts(db, QID, [built])
    [part] = [p for s, p in db.statements if "INSERT INTO quotation_parts" in s]
    assert part["deposit_computed"] == Decimal("278000.00") and part["deposit_overridden"] is False
    items = [p for s, p in db.statements if "INSERT INTO quotation_items" in s]
    assert [p["deposit_per_unit"] for p in items] == [Decimal("5000.00"), Decimal("8000.00"), Decimal("10000.00")]


def test_fetched_part_reports_the_changed_deposit():
    assert parts.deposit_changed({"deposit_computed": 278000, "deposit_overridden": True, "security_deposit": 200000})
    assert not parts.deposit_changed({"deposit_computed": 278000, "deposit_overridden": True, "security_deposit": 278000})
    assert not parts.deposit_changed({"deposit_computed": None, "deposit_overridden": False, "security_deposit": 5000})


# ---------------------------------------------------------------------------
# Category deposit endpoint (Store Manager / Admin, audited)
# ---------------------------------------------------------------------------

HANDSET = "a1000000-0000-4000-8000-000000000001"


class CategoryDB(FakeDB):
    def execute(self, statement, params=None):
        sql, params = str(statement), params or {}
        self.statements.append((sql, params))
        if "FROM product_categories" in sql and "WHERE category_id = :id" in sql:
            return FakeResult([{"category_id": HANDSET, "name": "Handset", "status": "Active",
                                "deposit_per_unit": Decimal("5000")}] if params["id"] == HANDSET else [])
        return FakeResult()


@pytest.mark.parametrize("role", ["Sales", "Sales Manager", "SDE", "Accounts", "Store Team"])
def test_only_store_manager_and_admin_edit_category_deposit(client_as, role):
    response = client_as(role).patch(f"{API}/products/categories/{HANDSET}", json={"deposit_per_unit": 6000})
    assert response.status_code == 403


@pytest.mark.parametrize("role", ["Store Manager", "Admin"])
def test_category_deposit_change_is_audited(client_as, role):
    client = client_as(role)
    db = CategoryDB()
    _use(db)
    response = client.patch(f"{API}/products/categories/{HANDSET}", json={"deposit_per_unit": 6000})
    assert response.status_code == 200
    assert response.json()["deposit_per_unit"] == 6000
    [(_, audit)] = [(s, p) for s, p in db.statements if "INSERT INTO product_category_audit" in s]
    assert json.loads(audit["before"]) == {"deposit_per_unit": 5000.0}
    assert json.loads(audit["after"]) == {"deposit_per_unit": 6000.0}
    assert db.commits == 1


def test_unchanged_category_deposit_writes_nothing(client_as):
    client = client_as("Store Manager")
    db = CategoryDB()
    _use(db)
    response = client.patch(f"{API}/products/categories/{HANDSET}", json={"deposit_per_unit": 5000})
    assert response.status_code == 200
    assert not [s for s, _ in db.statements if "UPDATE" in s or "INSERT" in s]


def test_unknown_category_is_404_and_negative_deposit_422(client_as):
    client = client_as("Admin")
    _use(CategoryDB())
    assert client.patch(f"{API}/products/categories/a1000000-0000-4000-8000-0000000000ff",
                        json={"deposit_per_unit": 1}).status_code == 404
    assert client.patch(f"{API}/products/categories/{HANDSET}", json={"deposit_per_unit": -1}).status_code == 422


def test_category_history_is_managers_only(client_as):
    assert client_as("Sales").get(f"{API}/products/categories/{HANDSET}/history").status_code == 403
    client = client_as("Store Manager")
    _use(CategoryDB())
    assert client.get(f"{API}/products/categories/{HANDSET}/history").status_code == 200


def test_product_effective_deposit_falls_back_to_category():
    from app.modules.products import service as products

    assert products.effective_deposit(None, 8000) == 8000.0
    assert products.effective_deposit(12000, 8000) == 12000.0
    assert products.effective_deposit(0, 8000) == 0.0
    assert products.effective_deposit(None, None) == 0.0


def test_migration_023_is_additive_and_idempotent():
    sql = (BACKEND / "migrations" / "023_security_deposit.sql").read_text(encoding="utf-8")
    assert sql.count("ADD COLUMN IF NOT EXISTS") == 5
    assert "CREATE TABLE IF NOT EXISTS product_category_audit" in sql
    # The seed only fills categories still at 0, so a re-run never overwrites a set value.
    assert sql.count("AND deposit_per_unit = 0") == 3
    upper = sql.upper()
    assert "DROP " not in upper and "DELETE FROM" not in upper


# ---------------------------------------------------------------------------
# 6. Duplicate-product report (read-only)
# ---------------------------------------------------------------------------

def _report():
    spec = importlib.util.spec_from_file_location("report_duplicate_products",
                                                  BACKEND / "scripts" / "report_duplicate_products.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_duplicate_report_groups_same_model_and_same_name():
    report = _report()
    products = [
        {"product_code": "KENWOOD-NX-3720", "brand": "Kenwood", "model_number": "NX-3720", "name": "Kenwood NX-3720",
         "category": "Base Station"},
        {"product_code": "NX-3720-VHF", "brand": "Unbranded", "model_number": "NX-3720 VHF", "name": "NX-3720 VHF",
         "category": "Base Station"},
        {"product_code": "MOTOROLA-SLR-5500", "brand": "Motorola", "model_number": "SLR 5500", "name": "SLR 5500",
         "category": "Base Station"},
        {"product_code": "AMP-001", "brand": "Generic", "model_number": "AMP-001", "name": "Amplifier BDA",
         "category": "Amplifier"},
        {"product_code": "UNBRANDED-AMPLIFIER-BDA", "brand": "Unbranded", "model_number": "Amplifier BDA",
         "name": "Amplifier BDA", "category": "Amplifier"},
    ]
    groups = report.duplicate_groups(products)
    assert [[p["product_code"] for p in g] for g in groups] == [
        ["AMP-001", "UNBRANDED-AMPLIFIER-BDA"],
        ["KENWOOD-NX-3720", "NX-3720-VHF"],
    ]


def test_duplicate_report_only_selects():
    source = (BACKEND / "scripts" / "report_duplicate_products.py").read_text(encoding="utf-8")
    for word in ("INSERT", "UPDATE ", "DELETE", "commit("):
        assert word not in source
