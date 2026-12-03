"""Phase 6b (DD-015): accessory master, compatibility, standard sets, kits and the seed mapping."""
import io
import json
import re
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException
from openpyxl import Workbook

from app.modules.accessories import expand
from app.modules.accessories import service
from app.modules.products import service as products
from tests.conftest import FakeDB, FakeResult

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import seed_accessories  # noqa: E402

MIGRATION = ROOT / "migrations" / "021_accessories_kits.sql"
ACTOR = {"user_id": "00000000-0000-0000-0000-000000000001", "role": "Store Manager"}
MODEL = "d7000000-0000-4000-8000-000000000001"
BAT, BAT2, CLIP, OLD = (f"d7100000-0000-4000-8000-00000000000{n}" for n in (1, 2, 3, 4))
KIT = "c7000000-0000-4000-8000-000000000002"
REMARK = "You need to buy these items because these items can't be reused."


def _acc(pid, name, accessory_type, label=None, active=True, code=None):
    return {"product_id": pid, "product_code": code or name.upper().replace(" ", "-"), "name": name,
            "accessory_type": accessory_type, "inclusion_label": label, "unit": "Nos", "sale_price": None,
            "rental_price": None, "hsn_code": None, "sac_code": None, "active": active}


# ---------------------------------------------------------------------------
# Kit expansion (pure)
# ---------------------------------------------------------------------------

AMP_KIT = {"kit_id": KIT, "name": "Amplifier installation kit", "target_sale_type": "Outright Sale",
           "default_remark": REMARK}
AMP_ITEMS = [
    {"kit_item_id": "i1", "product_id": "p1", "product_code": "GENERIC-ANT-AMP", "name": "Antenna for Amplifier",
     "qty_per_unit": 5, "unit": "Nos", "position": 1, "sale_price": 4200, "hsn_code": "852560111", "active": True},
    {"kit_item_id": "i2", "product_id": "p2", "product_code": "GENERIC-RF-AMP", "name": "RF Cable for Amplifier",
     "qty_per_unit": 150, "unit": "Mtrs", "position": 2, "sale_price": 395, "hsn_code": "85442010", "active": True},
    {"kit_item_id": "i3", "product_id": "p3", "name": "N-male Connector for Amplifier", "qty_per_unit": 10,
     "unit": "Nos", "position": 3, "sale_price": 425, "hsn_code": "85369090", "active": True},
    {"kit_item_id": "i4", "product_id": "p4", "name": "T-Connector for Amplifier", "qty_per_unit": 4,
     "unit": "Nos", "position": 4, "sale_price": 425, "hsn_code": "85369090", "active": True},
    {"kit_item_id": "i5", "product_id": "p5", "name": "Power Supply for Amplifier", "qty_per_unit": 1,
     "unit": "Nos", "position": 5, "sale_price": 3500, "hsn_code": "85044090", "active": True},
    {"kit_item_id": "i6", "product_id": "p6", "name": "Installation charges for Amplifier", "qty_per_unit": 1,
     "unit": "Nos", "position": 6, "sale_price": 10000, "sac_code": "998716", "active": True},
]


def test_kit_expansion_scales_qty_and_keeps_codes_prices_and_remark():
    lines, skipped = expand.expand_kit(AMP_KIT, AMP_ITEMS, 2, link_key="L1")
    assert skipped == []
    # Format C, 2 Amplifiers: 10 antennas, 300 m cable, 20 N-male, 8 T, 2 PS, 2 installations.
    assert [line["quantity"] for line in lines] == [10, 300, 20, 8, 2, 2]
    assert [line["rate"] for line in lines] == [4200, 395, 425, 425, 3500, 10000]
    assert lines[1]["unit"] == "Mtrs" and lines[0]["hsn_code"] == "852560111" and lines[0]["sac_code"] is None
    assert lines[5]["sac_code"] == "998716" and lines[5]["hsn_code"] is None
    assert {line["remark"] for line in lines} == {REMARK}
    origin = lines[0]["origin"]
    assert origin["source"] == "kit" and origin["kit_id"] == KIT and origin["link_key"] == "L1"
    assert origin["default"]["quantity"] == 10 and origin["default"]["rate"] == 4200


def test_kit_expansion_fractional_units_missing_price_and_inactive_item():
    items = [{**AMP_ITEMS[0], "sale_price": None}, {**AMP_ITEMS[1], "active": False}]
    lines, skipped = expand.expand_kit(AMP_KIT, items, 1.5)
    assert [line["quantity"] for line in lines] == [7.5]
    assert lines[0]["rate"] is None  # never auto-filled
    assert skipped == ["RF Cable for Amplifier"]


def test_kit_for_a_rental_part_uses_the_rental_price():
    lines, _ = expand.expand_kit({**AMP_KIT, "target_sale_type": "Rental"},
                                 [{**AMP_ITEMS[0], "rental_price": 300}], 1)
    assert lines[0]["rate"] == 300


# ---------------------------------------------------------------------------
# Inclusions text from slots (pure)
# ---------------------------------------------------------------------------

def test_inclusions_text_from_the_standard_set_slots():
    slots = [
        {"position": 2, "slot_type": "Belt Clip", "label": "Belt Clip", "qty": 1,
         "default_accessory": _acc(CLIP, "Belt clip KBH-18", "Belt Clip")},
        {"position": 1, "slot_type": "Battery", "label": "Li-on Battery", "qty": 1,
         "default_accessory": _acc(BAT, "KNB-45L", "Battery")},
        {"position": 3, "slot_type": "Antenna", "label": "Antenna", "qty": 1, "default_accessory": None},
        {"position": 4, "slot_type": "Carrying Case", "label": "Case", "qty": 1,
         "default_accessory": _acc(OLD, "Leather case", "Carrying Case", label="Leather Carrying Case")},
    ]
    entries = expand.slot_default_entries(slots)
    assert [e["source"] for e in entries] == ["default"] * 3
    # Accessory label first, then the slot label. Empty slots are not printed.
    assert expand.inclusions_text(entries) == "along with Li-on Battery, Belt Clip, Leather Carrying Case"
    assert expand.inclusions_text([]) == ""


# ---------------------------------------------------------------------------
# Role permissions
# ---------------------------------------------------------------------------

WRITES = [
    ("post", "/api/v1/accessories", {"code": "X", "name": "X", "accessory_type": "Battery"}),
    ("patch", f"/api/v1/accessories/{BAT}", {"name": "Y"}),
    ("post", f"/api/v1/accessories/{BAT}/deactivate", None),
    ("post", f"/api/v1/accessories/{BAT}/activate", None),
    ("put", f"/api/v1/products/{MODEL}/compatibility", {"accessory_ids": []}),
    ("put", f"/api/v1/products/{MODEL}/standard-set", {"slots": []}),
    ("post", "/api/v1/kits", {"name": "K", "applies_category_id": MODEL,
                              "items": [{"product_id": BAT, "qty_per_unit": 1}]}),
    ("patch", f"/api/v1/kits/{KIT}", {"name": "K2"}),
    ("post", f"/api/v1/kits/{KIT}/deactivate", None),
    ("get", "/api/v1/accessories", None),
    ("get", "/api/v1/accessories/export", None),
    ("get", "/api/v1/kits", None),
    ("get", f"/api/v1/kits/{KIT}/history", None),
]


@pytest.mark.parametrize("role", ["Sales", "Sales Manager", "SDE", "Order / Store", "Store Team", "Accounts"])
@pytest.mark.parametrize("method, path, body", WRITES)
def test_only_store_manager_and_admin_manage_the_master(client_as, role, method, path, body):
    client = client_as(role)
    response = getattr(client, method)(path, json=body) if body is not None else getattr(client, method)(path)
    assert response.status_code == 403


def test_master_import_endpoints_are_managers_only(client_as):
    for path in ("/api/v1/accessories/import", "/api/v1/accessories/compatibility/import"):
        response = client_as("Sales").post(path, files={"file": ("a.xlsx", b"x")})
        assert response.status_code == 403


@pytest.mark.parametrize("role", ["Sales", "Sales Manager", "SDE"])
def test_sales_roles_may_read_options_and_expand_kits(client_as, role, monkeypatch):
    monkeypatch.setattr(service, "quote_options", lambda db, pid: {
        "product_id": pid, "verified": False, "slots": [], "extras": [], "kits": [], "inclusions_text": ""})
    monkeypatch.setattr(service, "expand_kit", lambda db, kid, units, key: {
        "kit_id": kid, "kit_name": "K", "target_sale_type": "Outright Sale", "part_title": "T", "units": 2,
        "lines": [], "skipped": []})
    client = client_as(role)
    assert client.get(f"/api/v1/products/{MODEL}/quote-options").status_code == 200
    assert client.post(f"/api/v1/kits/{KIT}/expand", json={"units": 2}).status_code == 200


def test_store_manager_reaches_the_master(client_as):
    response = client_as("Store Manager").get("/api/v1/accessories")
    assert response.status_code == 200 and response.json()["items"] == []


def test_accessory_type_must_be_a_known_type(client_as):
    response = client_as("Store Manager").post("/api/v1/accessories", json={
        "code": "X1", "name": "Thing", "accessory_type": "Gadget"})
    assert response.status_code == 422


def test_kit_needs_exactly_one_target(client_as):
    body = {"name": "K", "items": [{"product_id": BAT, "qty_per_unit": 1}]}
    for target in ({}, {"applies_category_id": MODEL, "applies_product_id": MODEL}):
        assert client_as("Admin").post("/api/v1/kits", json={**body, **target}).status_code == 422


# ---------------------------------------------------------------------------
# Master change log (who, when, old -> new)
# ---------------------------------------------------------------------------

def _audits(db, table):
    return [p for s, p in db.statements if f"INSERT INTO {table}" in s]


STORED_ACC = {"product_id": BAT, "category_id": "c", "category": "Accessory", "product_code": "KNB-45L",
              "brand": "Kenwood", "model_number": "KNB-45L", "name": "Battery", "unit": "Nos",
              "sale_price": None, "rental_price": None, "gst_rate": 18, "accessory_type": "Battery",
              "inclusion_label": None, "status": "Active"}


def test_accessory_update_logs_old_and_new_values(monkeypatch):
    db = FakeDB()
    monkeypatch.setattr(products, "_fetch", lambda d, pid: dict(STORED_ACC))
    service.update_accessory(db, BAT, {"sale_price": 1200, "inclusion_label": "Li-on Battery", "name": "Battery"},
                             ACTOR)
    [audit] = _audits(db, "product_audit")
    assert audit["action"] == "updated" and audit["actor"] == ACTOR["user_id"] and audit["at"]
    assert json.loads(audit["before"]) == {"sale_price": None, "inclusion_label": None}
    assert json.loads(audit["after"]) == {"sale_price": 1200, "inclusion_label": "Li-on Battery"}


def test_a_product_is_not_an_accessory(monkeypatch):
    monkeypatch.setattr(products, "_fetch", lambda d, pid: {**STORED_ACC, "accessory_type": None})
    with pytest.raises(HTTPException) as error:
        service.update_accessory(FakeDB(), BAT, {"name": "x"}, ACTOR)
    assert error.value.status_code == 404


def _model(monkeypatch, linked, others=()):
    monkeypatch.setattr(service, "_model_row", lambda d, mid: {"product_id": MODEL, "name": "NX-420K"})
    monkeypatch.setattr(service, "_linked", lambda d, mid: [dict(a) for a in linked])
    known = {a["product_id"]: a for a in [*linked, *others]}
    monkeypatch.setattr(service, "_accessories_by_id", lambda d, ids: {i: known[i] for i in ids if i in known})


def test_compatibility_put_adds_removes_and_logs_codes(monkeypatch):
    _model(monkeypatch, [_acc(BAT, "Battery A", "Battery", code="BAT-A")],
           [_acc(CLIP, "Clip", "Belt Clip", code="CLIP")])
    db = FakeDB()
    service.put_compatibility(db, MODEL, [CLIP], ACTOR)
    inserts = [p for s, p in db.statements if "INSERT INTO product_compatibility" in s]
    deletes = [p for s, p in db.statements if "DELETE FROM product_compatibility" in s]
    assert [p["accessory"] for p in inserts] == [CLIP] and [p["accessory"] for p in deletes] == [BAT]
    [audit] = _audits(db, "accessory_master_audit")
    assert (audit["entity"], audit["entity_id"], audit["action"]) == ("compatibility", MODEL, "updated")
    assert json.loads(audit["before"]) == {"accessories": ["BAT-A"]}
    assert json.loads(audit["after"]) == {"accessories": ["CLIP"], "added": ["CLIP"], "removed": ["BAT-A"]}


def test_compatibility_put_without_change_logs_nothing(monkeypatch):
    _model(monkeypatch, [_acc(BAT, "Battery A", "Battery")])
    db = FakeDB()
    service.put_compatibility(db, MODEL, [BAT], ACTOR)
    assert _audits(db, "accessory_master_audit") == [] and _audits(db, "product_compatibility") == []


def test_compatibility_refuses_a_non_accessory(monkeypatch):
    _model(monkeypatch, [])
    with pytest.raises(HTTPException) as error:
        service.put_compatibility(FakeDB(), MODEL, [OLD], ACTOR)
    assert error.value.status_code == 422


def _slots_db(monkeypatch, before=()):
    monkeypatch.setattr(service, "_slots", lambda d, mid: list(before))
    return FakeDB()


def test_standard_set_default_must_be_compatible_active_and_of_the_slot_type(monkeypatch):
    _model(monkeypatch, [_acc(BAT, "Battery A", "Battery"), _acc(CLIP, "Clip", "Belt Clip")],
           [_acc(BAT2, "Battery B", "Battery"), _acc(OLD, "Old battery", "Battery", active=False)])
    db = _slots_db(monkeypatch)
    for default, message in ((BAT2, "not compatible"), (CLIP, "is a Belt Clip"), (OLD, "inactive")):
        with pytest.raises(HTTPException) as error:
            service._replace_slots(db, MODEL, [{"slot_type": "Battery", "label": "Li-on Battery",
                                                "default_accessory_id": default}], ACTOR, "updated")
        assert error.value.status_code == 422 and message in error.value.detail


def test_standard_set_of_an_unverified_model_accepts_any_active_accessory_of_the_type(monkeypatch):
    _model(monkeypatch, [], [_acc(BAT2, "Battery B", "Battery", code="BAT-B")])
    db = _slots_db(monkeypatch)
    service._replace_slots(db, MODEL, [{"slot_type": "Battery", "label": "Li-on Battery",
                                        "default_accessory_id": BAT2, "qty": 1}], ACTOR, "updated")
    [slot] = [p for s, p in db.statements if "INSERT INTO product_standard_slots" in s]
    assert slot["default"] == BAT2 and slot["position"] == 1
    [audit] = _audits(db, "accessory_master_audit")
    assert audit["entity"] == "standard_set" and json.loads(audit["before"]) == {"slots": []}
    assert json.loads(audit["after"])["slots"][0]["default"] == "BAT-B"


KIT_ROW = {"kit_id": KIT, "name": "Amplifier installation kit", "applies_product_id": None,
           "applies_product": None, "applies_category_id": MODEL, "applies_category": "Amplifier",
           "target_sale_type": "Outright Sale", "part_title": "Outright offer", "default_remark": REMARK,
           "status": "Active", "created_at": None, "updated_at": None}


def test_kit_update_logs_old_and_new_fields_and_items(monkeypatch):
    monkeypatch.setattr(service, "_kit_row", lambda d, kid: dict(KIT_ROW))
    items = [[{"product_id": BAT, "product_code": "KNB-45L", "qty_per_unit": 5.0, "unit": "Nos", "kit_item_id": "a",
               "position": 1}],
             [{"product_id": BAT, "product_code": "KNB-45L", "qty_per_unit": 6.0, "unit": "Nos", "kit_item_id": "b",
               "position": 1}]]
    calls = iter([items[0], items[1], items[1]])
    monkeypatch.setattr(service, "_kit_items", lambda d, kid: next(calls))
    monkeypatch.setattr(products, "_fetch", lambda d, pid: {"product_id": pid, "name": "x", "status": "Active",
                                                            "unit": "Nos"})
    db = FakeDB()
    service.update_kit(db, KIT, {"default_remark": "New remark",
                                 "items": [{"product_id": BAT, "qty_per_unit": 6}]}, ACTOR)
    [audit] = _audits(db, "accessory_master_audit")
    assert audit["entity"] == "kit" and audit["action"] == "updated"
    assert json.loads(audit["before"]) == {"default_remark": REMARK,
                                           "items": [{"product_code": "KNB-45L", "qty_per_unit": 5.0, "unit": "Nos"}]}
    assert json.loads(audit["after"]) == {"default_remark": "New remark",
                                          "items": [{"product_code": "KNB-45L", "qty_per_unit": 6.0, "unit": "Nos"}]}


def test_kit_deactivate_is_logged_and_expansion_refused(monkeypatch):
    monkeypatch.setattr(service, "_kit_row", lambda d, kid: dict(KIT_ROW))
    monkeypatch.setattr(service, "_kit_items", lambda d, kid: [])
    db = FakeDB()
    service.set_kit_active(db, KIT, False, ACTOR)
    [audit] = _audits(db, "accessory_master_audit")
    assert audit["action"] == "deactivated" and json.loads(audit["after"]) == {"status": "Inactive"}
    monkeypatch.setattr(service, "_kit_row", lambda d, kid: {**KIT_ROW, "status": "Inactive"})
    with pytest.raises(HTTPException) as error:
        service.expand_kit(FakeDB(), KIT, 2)
    assert error.value.status_code == 409


# ---------------------------------------------------------------------------
# Quote options: deactivated accessories are not offered, unverified models are not blocked
# ---------------------------------------------------------------------------

class OptionsDB(FakeDB):
    def execute(self, statement, params=None):
        sql = str(statement)
        self.statements.append((sql, params or {}))
        if "FROM kits" in sql:
            return FakeResult([{"kit_id": KIT, "name": "Amplifier installation kit",
                                "target_sale_type": "Outright Sale", "part_title": "T"}])
        return FakeResult()


def _options(monkeypatch, linked, pool):
    monkeypatch.setattr(products, "_fetch", lambda d, pid: {"product_id": MODEL, "category_id": "cat"})
    monkeypatch.setattr(service, "_linked", lambda d, mid: linked)
    monkeypatch.setattr(service, "_active_accessories", lambda d, t=None: [a for a in pool if a["active"]])
    monkeypatch.setattr(service, "_slots", lambda d, mid: [
        {"slot_id": "s1", "position": 1, "slot_type": "Battery", "label": "Li-on Battery", "qty": 1,
         "default_accessory": linked[0] if linked else None}])
    return service.quote_options(OptionsDB(), MODEL)


def test_quote_options_offer_only_compatible_active_accessories(monkeypatch):
    linked = [_acc(BAT, "Battery A", "Battery", "Li-on Battery"), _acc(CLIP, "Clip", "Belt Clip"),
              _acc(OLD, "Old battery", "Battery", active=False)]
    options = _options(monkeypatch, linked, [*linked, _acc(BAT2, "Battery B", "Battery")])
    assert options["verified"] is True
    [slot] = options["slots"]
    assert [a["product_id"] for a in slot["options"]] == [BAT]  # not BAT2 (incompatible), not OLD (inactive)
    assert slot["default"]["product_id"] == BAT
    assert {a["product_id"] for a in options["extras"]} == {BAT, CLIP}
    assert options["inclusions_text"] == "along with Li-on Battery"
    assert options["kits"][0]["name"] == "Amplifier installation kit"


def test_quote_options_of_a_model_without_compatibility_offer_all_and_are_unverified(monkeypatch):
    pool = [_acc(BAT2, "Battery B", "Battery"), _acc(OLD, "Old battery", "Battery", active=False)]
    options = _options(monkeypatch, [], pool)
    assert options["verified"] is False
    assert [a["product_id"] for a in options["slots"][0]["options"]] == [BAT2]


# ---------------------------------------------------------------------------
# Excel import (dry run)
# ---------------------------------------------------------------------------

def _xlsx(header, rows):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(header)
    for row in rows:
        sheet.append(row)
    data = io.BytesIO()
    workbook.save(data)
    return data.getvalue()


def test_accessory_import_dry_run_validates_without_saving(monkeypatch):
    monkeypatch.setattr(service, "_find_code", lambda d, code: (
        {"product_id": BAT, "accessory_type": "Battery"} if code == "KNB-45L" else None))
    data = _xlsx(service.COLUMNS, [
        ["KNB-45L", "Battery", "battery", "Kenwood", "Nos", 1200, None, "85076000", None, "Li-on Battery", None, "Yes"],
        ["rf cable", "RF Cable", "Cable", None, "mtrs", 395, None, "85442010", None, None, None, None],
        ["BAD", "Bad", "Gadget", None, "Box", "x", None, None, None, None, None, "maybe"],
        ["KNB-45L", "Again", "Battery", None, None, None, None, None, None, None, None, None],
    ])
    db = FakeDB()
    result = service.import_accessories(db, data, True, ACTOR)
    assert result["summary"] == {"create": 1, "update": 1, "error": 2} and result["saved"] is False
    assert [r["code"] for r in result["rows"]][:2] == ["KNB-45L", "RF-CABLE"]
    bad = result["rows"][2]["errors"]
    assert any("accessory_type" in e for e in bad) and any("unit" in e for e in bad)
    assert any("Duplicate" in e for e in result["rows"][3]["errors"])
    assert not [s for s, _ in db.statements if s.lstrip().startswith(("INSERT", "UPDATE"))]


# ---------------------------------------------------------------------------
# Seed mapping (pure)
# ---------------------------------------------------------------------------

def test_seed_maps_part_types_to_accessory_types_and_labels():
    row = lambda part, category="Charger": {"Part Type": part, "Category": category}  # noqa: E731
    assert seed_accessories.accessory_type_for(row("Charger Tray")) == ("Charger", "Charger Tray", True)
    assert seed_accessories.accessory_type_for(row("Leather Case", "Housing & Case")) == (
        "Carrying Case", "Leather Carrying Case", True)
    assert seed_accessories.accessory_type_for(row("Battery", "Battery")) == ("Battery", "Li-on Battery", True)
    assert seed_accessories.accessory_type_for(row("Mounting Bracket", "Mounting")) == (
        "Other", "Mounting Bracket", False)


def test_seed_takes_accessories_and_handset_antennas_only():
    assert seed_accessories.wanted({"Item Type": "Accessory", "Part Type": "Belt Clip"})
    assert seed_accessories.wanted({"Item Type": "Spare Part", "Part Type": "Antenna"})
    assert not seed_accessories.wanted({"Item Type": "Spare Part", "Part Type": "Housing"})
    assert not seed_accessories.wanted({"Item Type": "Installation", "Part Type": "GPS Antenna"})


def test_seed_brand_comes_from_the_compatible_models():
    models = {"M1": {"brand": "Kenwood", "model_number": "NX-420K", "device_type": "Handset"},
              "M2": {"brand": "Motorola", "model_number": "PRO-5350", "device_type": "Handset"}}
    rows = [{"Product ID": "P1", "Product Name": "Belt Clip for NX-420K", "Item Type": "Accessory",
             "Category": "Housing & Case", "Part Type": "Belt Clip", "Unit": "Nos"},
            {"Product ID": "P2", "Product Name": "Shared clip", "Item Type": "Accessory",
             "Category": "Housing & Case", "Part Type": "Belt Clip", "Unit": "Nos"}]
    links = [{"Product ID": "P1", "Model ID": "M1"}, {"Product ID": "P2", "Model ID": "M1"},
             {"Product ID": "P2", "Model ID": "M2"}]
    accessories, others = seed_accessories.map_accessories(rows, links, models)
    assert [(a["brand"], a["code"]) for a in accessories] == [("Kenwood", "KENWOOD-P1"), ("Generic", "GENERIC-P2")]
    assert others == [] and accessories[0]["inclusion_label"] == "Belt Clip"


def test_seed_slot_default_only_when_exactly_one_accessory_fits():
    compatible = [
        {"product_id": "b1", "inclusion_label": "Intrinsically Safe Battery"},
        {"product_id": "t1", "inclusion_label": "Charger Tray"},
        {"product_id": "a1", "inclusion_label": "Charger Adaptor"},
        {"product_id": "a2", "inclusion_label": "Charger Adaptor"},
        {"product_id": "w1", "inclusion_label": "Waterproof Carrying Case"},
    ]
    slots, empty = seed_accessories.derive_slots(compatible)
    defaults = {s["label"]: s["default_accessory_id"] for s in slots}
    assert [s["label"] for s in slots] == ["Li-on Battery", "Belt Clip", "Antenna", "Charger Adaptor",
                                           "Charger Tray", "Leather Carrying Case"]
    assert defaults == {"Li-on Battery": "b1", "Belt Clip": None, "Antenna": None, "Charger Adaptor": None,
                        "Charger Tray": "t1", "Leather Carrying Case": "w1"}
    assert empty == ["Belt Clip", "Antenna", "Charger Adaptor"]


# ---------------------------------------------------------------------------
# Migration 021
# ---------------------------------------------------------------------------

def test_migration_021_is_add_only_and_idempotent():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "DROP" not in sql.upper() and not re.search(r"\bUPDATE\s+\w+\s+SET", sql, re.I)
    comments = [line for line in sql.splitlines() if line.strip().startswith("--")]
    assert comments and not any(";" in line for line in comments)
    for table in ("product_compatibility", "product_standard_slots", "kits", "kit_items", "accessory_master_audit"):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in sql
    for column in ("accessory_type", "inclusion_label", "catalogue_ref"):
        assert f"products ADD COLUMN IF NOT EXISTS {column}" in sql
    for column in ("inclusions", "origin", "link_key"):
        assert f"quotation_items ADD COLUMN IF NOT EXISTS {column}" in sql
    assert sql.count("NOT EXISTS (SELECT 1 FROM") == 5 and "ON CONFLICT (name) DO NOTHING" in sql


def test_migration_021_seeds_the_format_c_kits():
    sql = MIGRATION.read_text(encoding="utf-8")
    for name, price in (("Antenna for Amplifier", "4200.00"), ("RF Cable for Amplifier", "395.00"),
                        ("T-Connector for Amplifier", "425.00"), ("Installation charges for Amplifier", "10000.00"),
                        ("Installation charges for Base Station", "5000.00")):
        assert re.search(re.escape(name) + r"', '(Nos|Mtrs)', " + re.escape(price), sql), name
    assert "'GENERIC-RF-AMP', 150, 2" in sql and "'GENERIC-ANT-AMP', 5, 1" in sql
    assert "'Base Station installation kit'" in sql and "'Amplifier installation kit'" in sql
