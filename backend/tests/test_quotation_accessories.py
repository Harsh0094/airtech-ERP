"""Phase 6c (DD-015): quotation lines with included accessories, extras and kits.

Covers the "along with ..." text, save-time compatibility / active checks, the "changed"
tag, the revision copy of the snapshot columns, the PDF and the blank-rate rule."""
import json
import re
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.modules.quotations import parts, pdf_service
from app.modules.quotations import service as quotation_service
from app.modules.quotations.schemas import QuotationCreate, QuotationDraftUpdate, QuotationItemIn, StatusChange
from tests.conftest import FakeDB, FakeResult
from tests.test_quotation_scope import ENQ, P_HANDSET, SALES, ScopeDB, _pdf_quote, _rendered_html

QID = "c6c00000-0000-4000-8000-000000000001"
PART = "d6c00000-0000-4000-8000-00000000000a"
BATTERY = "a6c00000-0000-4000-8000-000000000001"
BATTERY_IS = "a6c00000-0000-4000-8000-000000000002"
FOREIGN = "a6c00000-0000-4000-8000-000000000003"   # a battery of another brand
CLIP = "a6c00000-0000-4000-8000-000000000004"
OLD_CASE = "a6c00000-0000-4000-8000-000000000005"  # deactivated after it was quoted
EARPIECE = "a6c00000-0000-4000-8000-000000000006"
ANTENNA_BS = "a6c00000-0000-4000-8000-000000000007"
UNVERIFIED = "b6c00000-0000-4000-8000-000000000001"  # a model with no compatibility rows
MIGRATION = Path(__file__).resolve().parents[1] / "migrations" / "022_quotation_item_blank_rate.sql"

PRODUCTS = {
    P_HANDSET: ("KENWOOD-NX3220", "Kenwood NX-3220", "Active"),
    UNVERIFIED: ("HYTERA-X1", "Hytera X1", "Active"),
    BATTERY: ("KENWOOD-P0401", "Li-on Battery KNB-45L", "Active"),
    BATTERY_IS: ("KENWOOD-P0402", "Intrinsically Safe Battery", "Active"),
    FOREIGN: ("MOTO-P0900", "Motorola Battery", "Active"),
    CLIP: ("KENWOOD-P0410", "Belt Clip KBH-18", "Active"),
    OLD_CASE: ("KENWOOD-P0420", "Leather Case", "Inactive"),
    EARPIECE: ("KENWOOD-P0430", "Earpiece", "Active"),
    ANTENNA_BS: ("GENERIC-ANT-BS", "Antenna for Base Station", "Active"),
}
LINKS = {P_HANDSET: {BATTERY, BATTERY_IS, CLIP, OLD_CASE, EARPIECE}}


class AccessoryDB(ScopeDB):
    """ScopeDB plus the product status and compatibility lookups of validate_quote_lines."""

    def execute(self, statement, params=None):
        sql, params = str(statement), params or {}
        if "FROM product_compatibility" in sql:
            self.statements.append((sql, params))
            active = {k for k, v in PRODUCTS.items() if v[2] == "Active"}
            return FakeResult([{"model_product_id": m, "accessory_product_id": a}
                               for m in params["models"] for a in LINKS.get(m, ()) if a in active])
        if "SELECT product_id, product_code, name, status FROM products" in sql:
            self.statements.append((sql, params))
            return FakeResult([{"product_id": i, "product_code": PRODUCTS[i][0], "name": PRODUCTS[i][1],
                                "status": PRODUCTS[i][2]} for i in params["ids"] if i in PRODUCTS])
        if "FROM products WHERE CAST(product_id AS text) = ANY" in sql:
            self.statements.append((sql, params))
            return FakeResult([{"product_id": i} for i in params["ids"] if i in PRODUCTS])
        return super().execute(statement, params)


def inc(product_id, label, source="default", slot_type="Battery"):
    return {"slot_type": slot_type, "label": label, "inclusion_label": label, "product_id": product_id,
            "product_code": PRODUCTS[product_id][0], "name": PRODUCTS[product_id][1], "qty": 1, "source": source}


STANDARD = [inc(BATTERY, "Li-on Battery"), inc(CLIP, "Belt Clip", slot_type="Belt Clip")]


def radio(inclusions=None, model=P_HANDSET, **extra):
    default = {"description": "Rental Charges for Walkie-talkie", "quantity": 2, "unit": "Nos", "rate": 900,
               "hsn_code": None, "sac_code": "997316", "remark": None, "inclusions": STANDARD}
    return {"description": "Rental Charges for Walkie-talkie", "product_id": model, "quantity": 2, "rate": 900,
            "duration": 12, "sac_code": "997316", "link_key": "L1",
            "inclusions": STANDARD if inclusions is None else inclusions,
            "origin": {"source": "standard", "link_key": "L1", "default": default}, **extra}


def extra_line(product_id, rate=500):
    return {"description": PRODUCTS[product_id][1], "product_id": product_id, "quantity": 2, "rate": rate,
            "link_key": "L1", "origin": {"source": "extra", "link_key": "L1", "default": {
                "description": PRODUCTS[product_id][1], "quantity": 2, "unit": "Nos", "rate": rate}}}


def kit_line(product_id, quantity=1, rate=4200):
    return {"description": PRODUCTS[product_id][1], "product_id": product_id, "quantity": quantity, "rate": rate,
            "link_key": "L2", "remark": "You need to buy these items because these items can't be reused.",
            "origin": {"source": "kit", "kit_id": "k1", "kit_item_id": "ki1", "link_key": "L2", "default": {
                "description": PRODUCTS[product_id][1], "quantity": quantity, "unit": "Nos", "rate": rate,
                "remark": "You need to buy these items because these items can't be reused."}}}


def _create(monkeypatch, items, category="Rental"):
    db = AccessoryDB()
    monkeypatch.setattr(quotation_service, "sync_enquiry_status", lambda *a, **k: None)
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: {"quotation_id": qid})
    payload = QuotationCreate(enquiry_id=ENQ, subject="Radios", parts=[{"category": category, "items": items}])
    quotation_service.create_quotation(db, payload, SALES)
    return db


def _stored_items(db):
    return [p for s, p in db.statements if "INSERT INTO quotation_items" in s]


def _refused(monkeypatch, items, category="Rental"):
    with pytest.raises(HTTPException) as err:
        _create(monkeypatch, items, category)
    assert err.value.status_code == 422
    return err.value.detail


# ---------------------------------------------------------------------------
# "along with ..." text
# ---------------------------------------------------------------------------

SIX = [inc(BATTERY, "Li-on Battery"), inc(CLIP, "Belt Clip", slot_type="Belt Clip"),
       {"label": "Antenna"}, {"label": "Charger Adaptor"}, {"label": "Charger Tray"},
       {"label": "Slot label", "inclusion_label": "Leather Carrying Case"}]


def test_inclusions_text_follows_slot_order_and_labels():
    assert parts.inclusions_text(SIX) == ("along with Li-on Battery, Belt Clip, Antenna, Charger Adaptor, "
                                          "Charger Tray, Leather Carrying Case")
    assert parts.described({"description": "Rental Charges for Walkie-talkie.", "inclusions": SIX}) == (
        "Rental Charges for Walkie-talkie, along with Li-on Battery, Belt Clip, Antenna, Charger Adaptor, "
        "Charger Tray, Leather Carrying Case")
    assert parts.described({"description": "Radio", "inclusions": []}) == "Radio"


# ---------------------------------------------------------------------------
# Save-time checks
# ---------------------------------------------------------------------------

def test_standard_line_is_stored_with_its_snapshot(monkeypatch):
    [item] = _stored_items(_create(monkeypatch, [radio()]))
    assert [i["product_id"] for i in json.loads(item["inclusions"])] == [BATTERY, CLIP]
    assert json.loads(item["origin"])["source"] == "standard" and item["link_key"] == "L1"


def test_swap_to_a_compatible_accessory_is_accepted(monkeypatch):
    swapped = [inc(BATTERY_IS, "Li-on Battery", "swapped"), STANDARD[1]]
    [item] = _stored_items(_create(monkeypatch, [radio(swapped)]))
    assert json.loads(item["inclusions"])[0]["source"] == "swapped"


def test_swap_to_an_incompatible_accessory_is_refused(monkeypatch):
    detail = _refused(monkeypatch, [radio([inc(FOREIGN, "Li-on Battery", "swapped")])])
    assert "Motorola Battery is not compatible with Kenwood NX-3220" in detail


def test_unverified_model_is_not_blocked_but_inactive_items_are(monkeypatch):
    _create(monkeypatch, [radio([inc(FOREIGN, "Li-on Battery")], model=UNVERIFIED)])
    detail = _refused(monkeypatch, [radio([inc(OLD_CASE, "Leather Carrying Case")], model=UNVERIFIED)])
    assert "Leather Case is inactive" in detail


def test_extras_charged_and_included_are_checked_against_the_main_model(monkeypatch):
    included = STANDARD + [inc(EARPIECE, "Earpiece", "extra", "Earpiece/Headset")]
    db = _create(monkeypatch, [radio(included), extra_line(EARPIECE)])
    main, charged = _stored_items(db)
    assert json.loads(main["inclusions"])[-1]["source"] == "extra"
    assert json.loads(charged["origin"])["source"] == "extra" and charged["link_key"] == "L1"
    detail = _refused(monkeypatch, [radio(), extra_line(FOREIGN)])
    assert "Motorola Battery is not compatible with Kenwood NX-3220" in detail
    # Removing an extra is just a save without it.
    assert len(_stored_items(_create(monkeypatch, [radio()]))) == 1


def test_kit_lines_must_be_active(monkeypatch):
    _create(monkeypatch, [kit_line(ANTENNA_BS)], "Outright Sale")
    detail = _refused(monkeypatch, [kit_line(OLD_CASE)], "Outright Sale")
    assert "Leather Case is inactive" in detail


def test_deactivated_accessory_is_blocked_on_new_but_kept_on_an_existing_draft(monkeypatch):
    with_case = STANDARD + [inc(OLD_CASE, "Leather Carrying Case", slot_type="Carrying Case")]
    assert "Leather Case is inactive" in _refused(monkeypatch, [radio(with_case)])

    stored = {"part_id": PART, "position": 1, "letter": "A", "category": "Rental", "title": None,
              "show_tax": True, "note": None, "groups": [], "tax_percent": 18, "freight": 0,
              "security_deposit": 0, "terms": [], "payment_terms": None, "billing_terms": None,
              "master_terms_snapshot": None, "scope_clauses": [], "scope_subtitle": None,
              "items": [QuotationItemIn(**radio(with_case)).model_dump()]}
    old = {"quotation_id": QID, "status": "Draft", "is_latest_revision": True, "enquiry_id": ENQ,
           "category": "Rental", "subject": "Radios", "parts": [stored], "items": stored["items"],
           "subtotal": 0, "taxable_amount": 0, "tax_amount": 0, "total_amount": 0}
    db = AccessoryDB()
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: old)
    quotation_service.update_draft(db, QID, QuotationDraftUpdate(
        parts=[{"part_id": PART, "category": "Rental", "items": [radio(with_case, quantity=3)]}]), SALES)
    [item] = _stored_items(db)
    assert OLD_CASE in [i["product_id"] for i in json.loads(item["inclusions"])]
    # F23: the draft history records inclusion changes.
    db = AccessoryDB()
    quotation_service.update_draft(db, QID, QuotationDraftUpdate(
        parts=[{"part_id": PART, "category": "Rental", "items": [radio(STANDARD)]}]), SALES)
    [(_, history)] = [(s, p) for s, p in db.statements if "INSERT INTO quotation_status_history" in s]
    [items_change] = [c for c in json.loads(history["changes"]) if c["field"] == "items"]
    assert len(items_change["old"][0]["inclusions"]) == 3 and len(items_change["new"][0]["inclusions"]) == 2


# ---------------------------------------------------------------------------
# "changed" tag
# ---------------------------------------------------------------------------

def test_line_with_default_values_is_not_changed():
    assert parts.line_changes(radio()) == []
    assert parts.line_changes({"description": "Typed by hand", "rate": 1}) == []


def test_changed_fields_compare_against_the_origin_snapshot():
    line = radio(rate=850, remark="Special price")
    assert parts.line_changes(line) == ["rate", "remark"]
    assert parts.line_changes(radio(quantity="2.000", rate="900.00")) == []
    assert parts.line_changes({**kit_line(ANTENNA_BS), "quantity": 10}) == ["quantity"]


def test_swapped_or_removed_slot_and_included_extra_count_as_changed():
    assert parts.line_changes(radio([inc(BATTERY_IS, "Li-on Battery", "swapped"), STANDARD[1]])) == ["inclusions"]
    assert parts.line_changes(radio(STANDARD[:1])) == ["inclusions"]
    included = STANDARD + [inc(EARPIECE, "Earpiece", "extra", "Earpiece/Headset")]
    assert parts.line_changes(radio(included)) == ["inclusions"]


def test_fetch_decodes_the_snapshot_and_tags_the_line():
    from tests.test_quotation_parts import HEADER, StoredDB

    line = radio(rate=850)
    row = {**line, "item_id": "i1", "part_id": None, "group_no": 1, "locations": [],
           "inclusions": json.dumps(line["inclusions"]), "origin": json.dumps(line["origin"])}
    q = quotation_service._fetch(StoredDB(HEADER, [], [row]), QID)
    [item] = q["items"]
    assert item["changed"] is True and item["changed_fields"] == ["rate"]
    assert item["inclusions_text"] == "along with Li-on Battery, Belt Clip"
    assert item["origin"]["source"] == "standard"


def test_revision_copy_keeps_inclusions_origin_and_link_key():
    db = FakeDB()
    item = QuotationItemIn(**radio()).model_dump()
    quotation_service._copy_parts(db, "new-q", [{"part_id": "p1", "position": 1, "category": "Rental",
                                                 "groups": [], "items": [item]}])
    [stored] = _stored_items(db)
    assert stored["link_key"] == "L1" and json.loads(stored["origin"])["link_key"] == "L1"
    assert [i["product_id"] for i in json.loads(stored["inclusions"])] == [BATTERY, CLIP]


# ---------------------------------------------------------------------------
# Blank rate
# ---------------------------------------------------------------------------

def test_blank_rate_saves_and_counts_as_zero(monkeypatch):
    line = kit_line(ANTENNA_BS, rate=None)
    db = _create(monkeypatch, [line, kit_line(ANTENNA_BS, quantity=2)], "Outright Sale")
    blank, priced = _stored_items(db)
    assert blank["rate"] is None and str(blank["line_total"]) == "0.00"
    [part] = [p for s, p in db.statements if "INSERT INTO quotation_parts" in s]
    assert str(part["subtotal"]) == "8400.00"


def test_submit_for_approval_names_the_blank_rate_lines(monkeypatch):
    part_a = {"letter": "A", "items": [{"group_no": 1, "rate": 10}, {"group_no": 2, "rate": None}]}
    part_b = {"letter": "B", "items": [{"group_no": 1, "rate": None}, {"group_no": 1, "rate": 0}]}
    assert parts.blank_rate_lines([part_a, part_b]) == ["Part A 2a", "Part B 01"]
    assert parts.blank_rate_lines([part_b]) == ["01"]

    q = {"quotation_id": QID, "status": "Draft", "quotation_number": "QT-1", "parts": [part_a, part_b]}
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: q)
    db = FakeDB()
    with pytest.raises(HTTPException) as err:
        quotation_service.change_status(db, QID, StatusChange(status="Pending Approval"), SALES)
    assert err.value.status_code == 422
    assert err.value.detail.startswith("Rate is blank on Part A 2a, Part B 01.")
    assert not any("UPDATE quotations" in s for s, _ in db.statements)


def test_schema_accepts_a_blank_rate_but_not_a_negative_one():
    assert QuotationItemIn(description="x", quantity=1).rate is None
    with pytest.raises(ValueError):
        QuotationItemIn(description="x", quantity=1, rate=-1)


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------

def _pdf_part(items):
    for item, sr in zip(items, parts.item_numbers(items)):
        item["sr"] = sr
    totals = parts.part_totals(items, 0, 18, 0)
    return {"part_id": "p1", "position": 1, "letter": "A", "category": "Rental", "title": "Rental offer",
            "show_tax": True, "note": None, "groups": [], "tax_percent": 18, "freight": 0, "security_deposit": 0,
            "terms": [], "scope_clauses": [], "scope_subtitle": None, **totals, "items": items}


def test_pdf_prints_along_with_and_blank_rates_as_empty_cells(monkeypatch):
    items = [{**radio(SIX), "unit": "Nos"},
             {"description": "Charger", "quantity": 1, "unit": "Nos", "rate": None, "duration": 12}]
    quote = {**_pdf_quote([]), "parts": [_pdf_part(items)]}
    quote = {**quote, "parts": pdf_service.prepare_parts(quote)}
    html = _rendered_html(monkeypatch, quote)
    assert ("Rental Charges for Walkie-talkie, along with Li-on Battery, Belt Clip, Antenna, Charger Adaptor, "
            "Charger Tray, Leather Carrying Case.") in html
    row = re.search(r"Rental Charges for Charger\..*?</tr>", html, re.S).group(0)
    assert re.findall(r'<td class="num">([^<]*)</td>', row) == ["", ""]


# ---------------------------------------------------------------------------
# Migration
# ---------------------------------------------------------------------------

def test_migration_022_only_relaxes_the_rate_column():
    sql = MIGRATION.read_text(encoding="utf-8")
    body = [line for line in sql.splitlines() if line.strip() and not line.lstrip().startswith("--")]
    assert body == ["ALTER TABLE quotation_items ALTER COLUMN rate DROP NOT NULL;"]
    assert "DROP TABLE" not in sql.upper() and "DROP COLUMN" not in sql.upper()
