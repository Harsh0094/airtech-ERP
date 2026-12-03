"""Phase 5b (DD-014): multi-part quotations — data model, totals, terms / scope per part,
draft edits, F23 history, revision copy and approval on the overall total."""
import json
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.modules.quotations import parts
from app.modules.quotations import service as quotation_service
from app.modules.quotations.schemas import QuotationCreate, QuotationDraftUpdate, QuotationItemIn
from app.modules.sales_orders.schemas import SorItem
from tests.conftest import FakeDB, FakeResult
from tests.test_quotation_scope import ENQ, P_AMP, P_BASE, P_HANDSET, SALES, ScopeDB

QID = "c6000000-0000-4000-8000-000000000001"
PART_A = "d6000000-0000-4000-8000-00000000000a"
PART_B = "d6000000-0000-4000-8000-00000000000b"
MIGRATION = Path(__file__).resolve().parents[1] / "migrations" / "020_quotation_parts.sql"

OUTRIGHT = {
    "category": "Outright Sale", "title": "Outright offer for accessories of Public Mobile Radio Trunking System",
    "groups": [{"group_no": 1, "title": "Base Station items"}, {"group_no": 2, "title": "Amplifier items"}],
    "terms": ["GST extra at actual.", "Payment: 100% Advance for accessories."],
    "items": [
        {"description": "Antenna for Base Station", "quantity": 1, "rate": 4200, "group_no": 1,
         "hsn_code": "852560111", "remark": "You need to buy these items because these items cannot be reused."},
        {"description": "Installation charges for Amplifier", "quantity": 2, "rate": 10000, "group_no": 2,
         "sac_code": "998716"},
        {"description": "RF Cable for Base Station", "quantity": 50, "unit": "Mtrs", "rate": 395, "group_no": 1,
         "hsn_code": "85442010"},
    ],
}
RENTAL = {
    "category": "Rental", "title": "Rental offer for Walkie-talkie, Base Station and Amplifier",
    "security_deposit": 5000, "note": "Please note that the above offer is for Rental only.",
    "items": [
        {"description": "Rental Charges for Walkie-talkie", "product_id": P_HANDSET, "quantity": 2, "rate": 900,
         "duration": 12, "sac_code": "997316"},
        {"description": "Rental Charges for Special Amplifier", "product_id": P_AMP, "quantity": 2, "rate": 3000,
         "duration": 12, "sac_code": "997316", "locations_title": "Locations of Amplifier:",
         "locations": ["Basement 1 = 01 No.", " Terrace = 01 No. ", ""]},
    ],
}


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------

def test_single_group_numbers_01_02():
    assert parts.item_numbers([{}, {}, {"group_no": 1}]) == ["01.", "02.", "03."]


def test_several_groups_number_1a_1b_2a_in_group_rank():
    items = [{"group_no": 3}, {"group_no": 3}, {"group_no": 7}, {"group_no": 3}]
    assert parts.item_numbers(items) == ["1a.", "1b.", "2a.", "1c."]
    many = [{"group_no": 1}] * 28 + [{"group_no": 2}]
    assert parts.item_numbers(many)[25:] == ["1z.", "1aa.", "1ab.", "2a."]


def test_ordered_items_groups_lines_keeping_their_order():
    ordered = parts.ordered_items(OUTRIGHT["items"])
    assert [i["description"][:6] for i in ordered] == ["Antenn", "RF Cab", "Instal"]


def test_part_totals_follow_the_single_part_rule():
    totals = parts.part_totals([{"quantity": 2, "rate": "900", "duration": 12}], freight=0,
                               tax_percent=18, security_deposit=5000)
    assert totals == {"subtotal": Decimal("21600.00"), "taxable_amount": Decimal("21600.00"),
                      "tax_amount": Decimal("3888.00"), "total_basic_amount": Decimal("26600.00"),
                      "total_amount": Decimal("30488.00")}


def test_default_show_tax_only_hides_outright():
    assert parts.default_show_tax("Outright Sale") is False
    assert all(parts.default_show_tax(c) for c in ("Rental", "Airtime/Frequency", "CAMC", "NAMC"))


# ---------------------------------------------------------------------------
# Schema: parts or the flat single-part fields, never both
# ---------------------------------------------------------------------------

def test_create_accepts_parts_without_flat_fields():
    payload = QuotationCreate(enquiry_id=ENQ, subject="Offer", parts=[OUTRIGHT, RENTAL])
    assert payload.category is None and len(payload.parts) == 2
    assert payload.parts[1].items[1].locations == ["Basement 1 = 01 No.", "Terrace = 01 No."]


@pytest.mark.parametrize("extra", [{"items": OUTRIGHT["items"]}, {"freight": 10}, {"category": "Rental"},
                                   {"terms": []}])
def test_create_rejects_flat_part_fields_next_to_parts(extra):
    with pytest.raises(ValidationError, match="belong inside a part"):
        QuotationCreate(enquiry_id=ENQ, subject="Offer", parts=[OUTRIGHT], **extra)


def test_create_needs_parts_or_category_and_items():
    with pytest.raises(ValidationError, match="Send either parts or"):
        QuotationCreate(enquiry_id=ENQ, subject="Offer")
    with pytest.raises(ValidationError):
        QuotationCreate(enquiry_id=ENQ, subject="Offer", parts=[])


def test_draft_update_rejects_flat_part_fields_next_to_parts():
    with pytest.raises(ValidationError, match="belong inside a part"):
        QuotationDraftUpdate(parts=[RENTAL], security_deposit=0)
    assert QuotationDraftUpdate(parts=[RENTAL], subject="New").subject == "New"


def test_sor_item_carries_an_optional_part_label():
    assert SorItem(description="Radio", quantity=1, rate=1, part="Part B").part == "Part B"
    assert SorItem(description="Radio", quantity=1, rate=1).part is None


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------

def _create(monkeypatch, payload):
    db = ScopeDB()
    monkeypatch.setattr(quotation_service, "sync_enquiry_status", lambda *a, **k: None)
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: {"quotation_id": qid})
    quotation_service.create_quotation(db, payload, SALES)
    header = next(p for s, p in db.statements if "INSERT INTO quotations" in s)
    stored_parts = [p for s, p in db.statements if "INSERT INTO quotation_parts" in s]
    items = [p for s, p in db.statements if "INSERT INTO quotation_items" in s]
    return header, stored_parts, items


def test_create_two_parts_stores_each_part_and_sums_the_header(monkeypatch):
    payload = QuotationCreate(enquiry_id=ENQ, subject="Offer", tax_type="GST", parts=[OUTRIGHT, RENTAL])
    header, (a, b), items = _create(monkeypatch, payload)

    # Part A: 4200 + 20000 + 19750 = 43950, GST 7911, no deposit.
    assert (a["position"], a["category"], a["show_tax"]) == (1, "Outright Sale", False)
    assert a["subtotal"] == Decimal("43950.00") and a["tax_amount"] == Decimal("7911.00")
    assert a["total_basic_amount"] == Decimal("43950.00") and a["total_amount"] == Decimal("51861.00")
    assert json.loads(a["groups"]) == [{"group_no": 1, "title": "Base Station items"},
                                       {"group_no": 2, "title": "Amplifier items"}]
    assert json.loads(a["terms"]) == OUTRIGHT["terms"]  # sent terms are stored as sent
    assert json.loads(a["scope"]) == []
    # Part B: 21600 + 72000 = 93600, GST 16848, deposit 5000 -> basic 98600, grand 115448.
    assert (b["position"], b["category"], b["show_tax"]) == (2, "Rental", True)
    assert b["total_basic_amount"] == Decimal("98600.00") and b["total_amount"] == Decimal("115448.00")
    assert b["note"] == "Please note that the above offer is for Rental only."
    scope = json.loads(b["scope"])
    assert len(scope) == 25 and "refund the Security Deposit" in scope[-1]["text"]  # deposit > 0
    assert b["scope_subtitle"] == "RENTAL EQUIPMENT"
    assert json.loads(b["snapshot"])["category"] == "Rental"

    # Header: Part A's sale type and terms, totals summed over both parts.
    assert header["category"] == "Outright Sale" and json.loads(header["terms"]) == OUTRIGHT["terms"]
    assert header["subtotal"] == Decimal("137550.00") and header["total"] == Decimal("167309.00")
    assert header["basic"] == Decimal("142550.00") and header["deposit"] == Decimal("5000.00")

    # Items: grouped within their part, positions across the quotation, codes and locations stored.
    assert [(i["part_id"], i["position"], i["description"][:6]) for i in items] == [
        (a["part_id"], 1, "Antenn"), (a["part_id"], 2, "RF Cab"), (a["part_id"], 3, "Instal"),
        (b["part_id"], 4, "Rental"), (b["part_id"], 5, "Rental")]
    assert items[0]["hsn_code"] == "852560111" and items[2]["sac_code"] == "998716"
    assert json.loads(items[4]["locations"]) == ["Basement 1 = 01 No.", "Terrace = 01 No."]
    assert items[4]["locations_title"] == "Locations of Amplifier:"


def test_flat_create_is_one_part_with_gst_rows(monkeypatch):
    payload = QuotationCreate(enquiry_id=ENQ, category="Outright Sale", subject="Radios", freight=500,
                              items=[{"description": "Radio", "quantity": 10, "rate": 2500}])
    header, [part], items = _create(monkeypatch, payload)
    assert part["show_tax"] is True and part["title"] is None
    assert part["total_amount"] == header["total"] == Decimal("30090.00")
    assert part["freight"] == header["freight"]
    assert items[0]["part_id"] == part["part_id"] and items[0]["group_no"] == 1


def test_explicit_show_tax_wins(monkeypatch):
    payload = QuotationCreate(enquiry_id=ENQ, subject="Offer", parts=[{**OUTRIGHT, "show_tax": True}, RENTAL])
    _, (a, _), _ = _create(monkeypatch, payload)
    assert a["show_tax"] is True


# ---------------------------------------------------------------------------
# Read
# ---------------------------------------------------------------------------

class StoredDB(FakeDB):
    def __init__(self, header, part_rows, item_rows):
        super().__init__()
        self.header, self.part_rows, self.item_rows = header, part_rows, item_rows

    def execute(self, statement, params=None):
        sql = str(statement)
        self.statements.append((sql, params or {}))
        if "FROM quotation_parts" in sql:
            return FakeResult(self.part_rows)
        if "FROM quotation_items" in sql:
            return FakeResult(self.item_rows)
        if "MAX(revision)" in sql:
            return FakeResult([{"latest_revision": 1}])
        if "FROM quotations WHERE quotation_id" in sql:
            return FakeResult([self.header])
        return FakeResult()


HEADER = {"quotation_id": QID, "quotation_number": "QT-1", "revision": 1, "category": "Outright Sale",
          "terms_json": "[]", "scope_json": "[]", "attendees": "[]", "tax_percent": 18, "freight": 0,
          "security_deposit": 0, "subtotal": 100, "taxable_amount": 100, "tax_amount": 18,
          "total_basic_amount": 100, "total_amount": 118}


def test_fetch_hands_each_part_its_items_with_printed_numbers():
    part_rows = [
        {"part_id": PART_A, "position": 1, "category": "Outright Sale", "title": "Accessories", "show_tax": False,
         "groups": [{"group_no": 1, "title": "Base"}], "terms_json": ["A1"], "scope_json": []},
        {"part_id": PART_B, "position": 2, "category": "Rental", "title": "Rental", "show_tax": True,
         "groups": "[]", "terms_json": "[\"B1\"]", "scope_json": "[\"Clause\"]"},
    ]
    items = [
        {"item_id": "i1", "part_id": PART_A, "group_no": 1, "description": "x", "locations": None},
        {"item_id": "i2", "part_id": PART_A, "group_no": 2, "description": "y", "locations": "[\"Roof\"]"},
        {"item_id": "i3", "part_id": PART_B, "group_no": 1, "description": "z", "locations": []},
        {"item_id": "i4", "part_id": None, "group_no": 1, "description": "orphan", "locations": []},
    ]
    q = quotation_service._fetch(StoredDB(HEADER, part_rows, items), QID)
    a, b = q["parts"]
    assert (a["letter"], b["letter"]) == ("A", "B")
    assert [i["item_id"] for i in a["items"]] == ["i1", "i2", "i4"]  # unknown part -> Part A
    assert a["item_numbers"] == ["1a.", "2a.", "1b."]
    assert [i["sr"] for i in b["items"]] == ["01."] and b["items"][0]["part_letter"] == "B"
    assert a["groups"] == [{"group_no": 1, "title": "Base"}, {"group_no": 2, "title": None}]
    assert b["terms"] == ["B1"] and b["scope_clauses"] == [{"text": "Clause"}]
    assert q["items"][1]["locations"] == ["Roof"] and a["show_tax"] is False


def test_fetch_without_part_rows_is_one_part_from_the_header():
    q = quotation_service._fetch(StoredDB(HEADER, [], [{"item_id": "i1", "description": "x"}]), QID)
    [part] = q["parts"]
    assert part["part_id"] == QID and part["category"] == "Outright Sale" and part["show_tax"] is True
    assert part["total_amount"] == 118 and [i["item_id"] for i in part["items"]] == ["i1"]


# ---------------------------------------------------------------------------
# Draft edit
# ---------------------------------------------------------------------------

def _stored_part(part_id, position, spec, **extra):
    return {"part_id": part_id, "position": position, "letter": parts.letter(position),
            "category": spec["category"], "title": spec["title"], "show_tax": True, "note": spec.get("note"),
            "groups": parts.normalize_groups(spec.get("groups"), spec["items"]), "tax_percent": 18, "freight": 0, "security_deposit": spec.get("security_deposit", 0),
            "terms": ["Stored term"], "payment_terms": None, "billing_terms": None,
            "master_terms_snapshot": {"category": spec["category"], "terms": [
                {"sequence": 1, "text": "Stored term", "source": "master"}]},
            "scope_clauses": [{"text": "Stored clause"}], "scope_subtitle": "SAVED",
            "items": [QuotationItemIn(**i).model_dump() for i in spec["items"]], **extra}


def _draft(stored_parts):
    return {"quotation_id": QID, "status": "Draft", "is_latest_revision": True, "enquiry_id": ENQ,
            "category": stored_parts[0]["category"], "subject": "Offer", "parts": stored_parts,
            "subtotal": 0, "taxable_amount": 0, "tax_amount": 0, "total_amount": 0, "items": []}


def _edit(monkeypatch, old, payload):
    db = ScopeDB()
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: old)
    quotation_service.update_draft(db, QID, payload, SALES)
    return db


def test_parts_edit_keeps_snapshots_of_known_parts_and_records_part_fields(monkeypatch):
    # 6d: an Outright part's Payment defaults to Advance (last term), so the stored part has it.
    outright = _stored_part(PART_A, 1, OUTRIGHT, payment_terms="Advance")
    outright["terms"] = ["Stored term", "Payment: Advance."]
    old = _draft([outright, _stored_part(PART_B, 2, RENTAL)])
    rental = {k: v for k, v in RENTAL.items() if k != "note"}
    payload = QuotationDraftUpdate(parts=[
        {"part_id": PART_A, **{k: v for k, v in OUTRIGHT.items() if k != "terms"}},
        {"part_id": PART_B, **rental, "note": "Changed note"},
        {"category": "CAMC", "title": "Maintenance", "items": [{"description": "Visit", "quantity": 1, "rate": 1}]},
    ])
    db = _edit(monkeypatch, old, payload)
    a, b, c = [p for s, p in db.statements if "INSERT INTO quotation_parts" in s]
    # Known parts keep their id and their stored terms / scope (omitted in the request).
    assert (a["part_id"], b["part_id"]) == (PART_A, PART_B)
    assert json.loads(a["terms"]) == ["Stored term", "Payment: Advance."]
    assert json.loads(b["terms"]) == ["Stored term"] and json.loads(b["scope"]) == [{"text": "Stored clause"}]
    assert b["scope_subtitle"] == "SAVED" and json.loads(b["snapshot"])["terms"][0]["source"] == "master"
    # A new part gets a fresh id, the master terms for its sale type and no scope.
    assert c["part_id"] not in (PART_A, PART_B) and c["category"] == "CAMC" and json.loads(c["scope"]) == []
    assert [s for s, _ in db.statements if s.startswith("DELETE")] == [
        "DELETE FROM quotation_items WHERE quotation_id=:id", "DELETE FROM quotation_parts WHERE quotation_id=:id"]
    [(_, history)] = [(s, p) for s, p in db.statements if "INSERT INTO quotation_status_history" in s]
    fields = [c["field"] for c in json.loads(history["changes"])]
    assert "part_B.note" in fields and "part_C" in fields and "total_amount" in fields
    assert not any(f.startswith("part_A.") for f in fields)  # Part A unchanged


def test_unknown_part_id_is_treated_as_a_new_part(monkeypatch):
    old = _draft([_stored_part(PART_A, 1, OUTRIGHT)])
    payload = QuotationDraftUpdate(parts=[{"part_id": PART_B, **{k: v for k, v in RENTAL.items()}}])
    db = _edit(monkeypatch, old, payload)
    [part] = [p for s, p in db.statements if "INSERT INTO quotation_parts" in s]
    assert part["part_id"] not in (PART_A, PART_B)
    assert len(json.loads(part["scope"])) == 25  # default rental scope, deposit > 0


def test_flat_part_edit_of_a_multi_part_draft_is_refused(monkeypatch):
    from fastapi import HTTPException

    old = _draft([_stored_part(PART_A, 1, OUTRIGHT), _stored_part(PART_B, 2, RENTAL)])
    with pytest.raises(HTTPException) as err:
        _edit(monkeypatch, old, QuotationDraftUpdate(freight=100))
    assert err.value.status_code == 422
    # Header-only fields remain editable without parts.
    db = _edit(monkeypatch, old, QuotationDraftUpdate(subject="New subject"))
    assert not any("quotation_parts" in s for s, _ in db.statements)


def test_single_part_edit_keeps_pre_phase5_field_names(monkeypatch):
    old = _draft([_stored_part(PART_A, 1, RENTAL)])
    payload = QuotationDraftUpdate(parts=[{"part_id": PART_A, **RENTAL, "note": "Other"}])
    db = _edit(monkeypatch, old, payload)
    [(_, history)] = [(s, p) for s, p in db.statements if "INSERT INTO quotation_status_history" in s]
    assert "note" in [c["field"] for c in json.loads(history["changes"])]


# ---------------------------------------------------------------------------
# Revision copy, approval rules, presets, migration
# ---------------------------------------------------------------------------

def test_revision_copy_gives_new_part_ids_and_keeps_snapshots():
    db = FakeDB()
    stored = [_stored_part(PART_A, 1, OUTRIGHT), _stored_part(PART_B, 2, RENTAL)]
    quotation_service._copy_parts(db, "new-q", stored)
    a, b = [p for s, p in db.statements if "INSERT INTO quotation_parts" in s]
    assert a["qid"] == "new-q" and a["part_id"] not in (PART_A, PART_B) and b["part_id"] != a["part_id"]
    assert json.loads(b["snapshot"]) == stored[1]["master_terms_snapshot"]
    assert json.loads(b["scope"]) == [{"text": "Stored clause"}]
    items = [p for s, p in db.statements if "INSERT INTO quotation_items" in s]
    assert {i["part_id"] for i in items} == {a["part_id"], b["part_id"]} and len(items) == 5


class RulesDB(FakeDB):
    def __init__(self, rules):
        super().__init__()
        self.rules = rules

    def execute(self, statement, params=None):
        self.statements.append((str(statement), params or {}))
        return FakeResult(self.rules) if "quotation_approval_rules" in str(statement) else FakeResult()


def test_approval_rule_matches_any_part_and_the_overall_total():
    rule = {"rule_id": "r1", "minimum_amount": 100000, "maximum_amount": None, "categories": ["Rental"],
            "customer_ids": [], "requires_approval": True}
    quote = {"category": "Outright Sale", "total_amount": 167309,
             "parts": [{"category": "Outright Sale"}, {"category": "Rental"}]}
    assert quotation_service._approval_rule_for(RulesDB([rule]), quote)["rule_id"] == "r1"
    assert quotation_service._approval_rule_for(RulesDB([rule]), {**quote, "parts": quote["parts"][:1]}) is None
    assert quotation_service._approval_rule_for(RulesDB([rule]), {**quote, "total_amount": 99999}) is None


def test_part_note_presets_default_and_admin_override(client_as, monkeypatch):
    response = client_as("Sales").get("/api/v1/quotations/part-note-presets")
    assert response.status_code == 200
    assert "Airtalk Solutions and Services Private Limited" in response.json()["Rental"][0]
    monkeypatch.setattr(quotation_service, "get_config_value",
                        lambda db, key, default: {"Rental": ["Custom", " "], "CAMC": "bad"})
    assert client_as("Sales").get("/api/v1/quotations/part-note-presets").json() == {"Rental": ["Custom"]}
    assert client_as("Store Team").get("/api/v1/quotations/part-note-presets").status_code == 403


def test_migration_020_is_additive_and_idempotent():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS quotation_parts" in sql
    for column in ("part_id", "group_no", "hsn_code", "sac_code", "remark", "locations_title", "locations"):
        assert f"ALTER TABLE quotation_items ADD COLUMN IF NOT EXISTS {column} " in sql
    assert "DROP " not in sql.upper() and "DELETE FROM" not in sql.upper()
    # The backfill never duplicates and only links unlinked items.
    assert "WHERE NOT EXISTS (SELECT 1 FROM quotation_parts p WHERE p.quotation_id = q.quotation_id)" in sql
    assert "WHERE i.part_id IS NULL" in sql
    assert "UPDATE quotations" not in sql
