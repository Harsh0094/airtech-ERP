"""Phase 6b (DD-015) against a real, migrated PostgreSQL (see tests/pg_server.py): migration 021
re-runs cleanly, the seeded Format C kits expand, the master API writes and audits, Sales
cannot change the master, and the catalogue seed runs (rolled back afterwards)."""
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from tests.test_e2e_enquiry_to_delivery import API, _ok, _setup_users

pytestmark = pytest.mark.e2e

ROOT = Path(__file__).resolve().parents[1]
AMP_KIT = "c7000000-0000-4000-8000-000000000002"
BASE_KIT = "c7000000-0000-4000-8000-000000000001"


def _engine(url):
    return create_engine(url.replace("postgresql://", "postgresql+psycopg://", 1))


def test_migration_021_runs_twice(e2e_database_url):
    sql = (ROOT / "migrations" / "021_accessories_kits.sql").read_text(encoding="utf-8")
    statements = [s.strip() for s in sql.split(";") if s.strip() and not all(
        line.strip().startswith("--") or not line.strip() for line in s.splitlines())]
    engine = _engine(e2e_database_url)
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))
        kits = connection.execute(text("SELECT COUNT(*) FROM kits WHERE kit_id IN (:a, :b)"),
                                  {"a": AMP_KIT, "b": BASE_KIT}).scalar()
        items = connection.execute(text("SELECT COUNT(*) FROM kit_items WHERE kit_id IN (:a, :b)"),
                                   {"a": AMP_KIT, "b": BASE_KIT}).scalar()
        seeded = connection.execute(text("SELECT COUNT(*) FROM products WHERE product_code LIKE 'GENERIC-%'"
                                         " AND accessory_type IS NOT NULL")).scalar()
    engine.dispose()
    assert (kits, items, seeded) == (2, 11, 11)


def test_accessory_master_kits_and_quote_options(e2e_client, e2e_database_url):
    client, run = e2e_client, uuid4().hex[:6].upper()
    users = _setup_users(client, e2e_database_url, run.lower())
    admin, sales = users["admin"]["headers"], users["sales"]["headers"]
    store_manager = users["store_manager"]["headers"]

    # Seeded Format C kit: 2 Amplifiers -> 10 / 300 / 20 / 8 / 2 / 2, codes, prices and remark.
    expansion = _ok(client.post(f"{API}/kits/{AMP_KIT}/expand", headers=sales, json={"units": 2}))
    lines = expansion["lines"]
    assert [line["quantity"] for line in lines] == [10, 300, 20, 8, 2, 2]
    assert [line["rate"] for line in lines] == [4200, 395, 425, 425, 3500, 10000]
    assert lines[0]["description"] == "Antenna for Amplifier" and lines[0]["hsn_code"] == "852560111"
    assert lines[1]["unit"] == "Mtrs" and lines[5]["sac_code"] == "998716"
    assert {line["remark"] for line in lines} == {"You need to buy these items because these items can't be reused."}
    base = _ok(client.post(f"{API}/kits/{BASE_KIT}/expand", headers=sales, json={"units": 1}))["lines"]
    assert [(line["description"], line["quantity"]) for line in base] == [
        ("Antenna for Base Station", 1), ("RF Cable for Base Station", 50), ("N-male Connector for Base Station", 2),
        ("Power Supply for Base Station", 1), ("Installation charges for Base Station", 1)]

    # A handset model and two batteries, one compatible.
    categories = {c["name"]: c["category_id"] for c in _ok(client.get(f"{API}/products/categories", headers=sales))}
    model = _ok(client.post(f"{API}/products", headers=store_manager, json={
        "category_id": categories["Handset"], "brand": "Kenwood", "model_number": f"NX{run}",
        "name": f"Kenwood NX{run}"}), 201)
    battery = _ok(client.post(f"{API}/accessories", headers=store_manager, json={
        "code": f"BAT{run}", "name": "Battery KNB-45L", "accessory_type": "Battery", "brand": "Kenwood",
        "inclusion_label": "Li-on Battery", "hsn_code": "85076000"}), 201)
    other = _ok(client.post(f"{API}/accessories", headers=admin, json={
        "code": f"BAT{run}X", "name": "Other battery", "accessory_type": "Battery"}), 201)
    clip = _ok(client.post(f"{API}/accessories", headers=store_manager, json={
        "code": f"CLIP{run}", "name": "Belt clip", "accessory_type": "Belt Clip"}), 201)
    assert battery["accessory_type"] == "Battery" and battery["category"] == "Accessory"
    assert battery["product_code"] == f"BAT{run}" and battery["sale_price_missing"] is True

    # Sales cannot change the master.
    assert client.post(f"{API}/accessories", headers=sales, json={
        "code": "NO", "name": "No", "accessory_type": "Battery"}).status_code == 403
    assert client.put(f"{API}/products/{model['product_id']}/compatibility", headers=sales,
                      json={"accessory_ids": []}).status_code == 403

    # No compatibility yet: unverified, every active battery offered.
    options = _ok(client.get(f"{API}/products/{model['product_id']}/quote-options", headers=sales))
    assert options["verified"] is False and options["slots"] == []

    mid = model["product_id"]
    compat = _ok(client.put(f"{API}/products/{mid}/compatibility", headers=store_manager,
                            json={"accessory_ids": [battery["product_id"], clip["product_id"]]}))
    assert compat["verified"] is True and len(compat["accessories"]) == 2
    bad = client.put(f"{API}/products/{mid}/standard-set", headers=store_manager, json={"slots": [
        {"slot_type": "Battery", "label": "Li-on Battery", "default_accessory_id": other["product_id"]}]})
    assert bad.status_code == 422 and "not compatible" in bad.json()["detail"]
    std = _ok(client.put(f"{API}/products/{mid}/standard-set", headers=store_manager, json={"slots": [
        {"slot_type": "Battery", "label": "Battery", "default_accessory_id": battery["product_id"]},
        {"slot_type": "Belt Clip", "label": "Belt Clip", "default_accessory_id": clip["product_id"]},
        {"slot_type": "Antenna", "label": "Antenna"}]}))
    assert std["inclusions_text"] == "along with Li-on Battery, Belt Clip"

    options = _ok(client.get(f"{API}/products/{mid}/quote-options", headers=sales))
    assert options["verified"] is True and options["inclusions_text"] == "along with Li-on Battery, Belt Clip"
    battery_slot = options["slots"][0]
    assert [a["product_id"] for a in battery_slot["options"]] == [battery["product_id"]]  # compatible only

    # Removing a slot default from compatibility is refused until the slot changes.
    assert client.put(f"{API}/products/{mid}/compatibility", headers=store_manager,
                      json={"accessory_ids": [clip["product_id"]]}).status_code == 409

    # Deactivated accessories are no longer offered.
    _ok(client.post(f"{API}/accessories/{clip['product_id']}/deactivate", headers=store_manager))
    options = _ok(client.get(f"{API}/products/{mid}/quote-options", headers=sales))
    assert clip["product_id"] not in [a["product_id"] for a in options["extras"]]
    assert options["inclusions_text"] == "along with Li-on Battery"

    # Change log: who, when, old -> new.
    _ok(client.patch(f"{API}/accessories/{battery['product_id']}", headers=store_manager, json={"sale_price": 1200}))
    history = _ok(client.get(f"{API}/accessories/{battery['product_id']}/history", headers=store_manager))
    assert history[0]["action"] == "updated" and history[0]["before_data"] == {"sale_price": None}
    assert history[0]["after_data"] == {"sale_price": 1200} and history[0]["actor_name"] == "Demo Store Manager"
    model_log = _ok(client.get(f"{API}/products/{mid}/accessory-history", headers=store_manager))
    assert [h["entity"] for h in model_log] == ["standard_set", "compatibility"]
    assert model_log[1]["after_data"]["added"] == sorted([f"BAT{run}", f"CLIP{run}"])

    # Kits: create for this model, edit, history, deactivate.
    kit = _ok(client.post(f"{API}/kits", headers=store_manager, json={
        "name": f"Spare kit {run}", "applies_product_id": mid, "default_remark": "Spares",
        "items": [{"product_id": battery["product_id"], "qty_per_unit": 2}]}), 201)
    assert kit["items"][0]["qty_per_unit"] == 2 and kit["target_sale_type"] == "Outright Sale"
    kit = _ok(client.patch(f"{API}/kits/{kit['kit_id']}", headers=store_manager, json={
        "items": [{"product_id": battery["product_id"], "qty_per_unit": 3}]}))
    assert kit["items"][0]["qty_per_unit"] == 3
    options = _ok(client.get(f"{API}/products/{mid}/quote-options", headers=sales))
    assert [k["name"] for k in options["kits"]] == [f"Spare kit {run}"]
    _ok(client.post(f"{API}/kits/{kit['kit_id']}/deactivate", headers=admin))
    assert client.post(f"{API}/kits/{kit['kit_id']}/expand", headers=sales, json={"units": 1}).status_code == 409
    kit_log = _ok(client.get(f"{API}/kits/{kit['kit_id']}/history", headers=store_manager))
    assert [h["action"] for h in kit_log] == ["deactivated", "updated", "created"]
    assert kit_log[1]["before_data"]["items"] == [{"product_code": f"BAT{run}", "qty_per_unit": 2, "unit": "Nos"}]

    # Export round-trips through import (dry run: everything already exists).
    exported = client.get(f"{API}/accessories/compatibility/export", headers=store_manager)
    assert exported.status_code == 200
    result = _ok(client.post(f"{API}/accessories/compatibility/import", headers=store_manager,
                             files={"file": ("c.xlsx", exported.content)}))
    assert result["summary"]["error"] == 0 and result["summary"]["create"] == 0
    accessories = client.get(f"{API}/accessories/export", headers=store_manager)
    result = _ok(client.post(f"{API}/accessories/import", headers=store_manager,
                             files={"file": ("a.xlsx", accessories.content)}))
    assert result["summary"]["error"] == 0 and result["summary"]["create"] == 0


def test_catalogue_seed_runs_against_the_real_schema(e2e_client, e2e_database_url):
    """Seed models (committed, as seed_products.py would) then the accessory seed, rolled back."""
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import seed_accessories
    import seed_products
    from app.modules.products.service import import_rows

    users = _setup_users(e2e_client, e2e_database_url, uuid4().hex[:6])
    actor = {"user_id": users["admin"]["id"]}
    engine = _engine(e2e_database_url)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    try:
        rows, _ = seed_products.map_models(seed_products.read_models(seed_products.DEFAULT_FILE))
        assert import_rows(db, rows, False, actor)["summary"]["error"] == 0
        report, notes = seed_accessories.run(db, seed_products.DEFAULT_FILE, actor)
        assert report["accessories created"] + report["accessories updated or unchanged"] >= 260
        assert report["compatibility links added"] > 0 and report["standard sets created"] > 0
        assert report["slots with a default"] > 0
        assert all("Mounting" in line or "Other" in line or "Part Type" in line for line in notes["other"])
        text_ = db.execute(text("""SELECT COUNT(*) FROM product_standard_slots""")).scalar()
        assert text_ >= 6 * report["standard sets created"]
    finally:
        db.rollback()
        db.close()
        engine.dispose()


def test_quotation_with_standard_set_kit_and_blank_rate(e2e_client, e2e_database_url):
    """Phase 6c (DD-015): a radio line with its standard set, the Format C amplifier kit in an
    Outright part, the compatibility check, the "changed" tag, and a blank rate that blocks
    Submit for approval until it is filled (migration 022)."""
    client, run = e2e_client, uuid4().hex[:6].upper()
    users = _setup_users(client, e2e_database_url, run.lower())
    manager, sales = users["manager"]["headers"], users["sales"]["headers"]
    store_manager = users["store_manager"]["headers"]

    categories = {c["name"]: c["category_id"] for c in _ok(client.get(f"{API}/products/categories", headers=sales))}
    model = _ok(client.post(f"{API}/products", headers=store_manager, json={
        "category_id": categories["Handset"], "brand": "Kenwood", "model_number": f"NX{run}",
        "name": f"Kenwood NX{run}", "rental_price": 900}), 201)
    battery = _ok(client.post(f"{API}/accessories", headers=store_manager, json={
        "code": f"QB{run}", "name": "Battery KNB-45L", "accessory_type": "Battery",
        "inclusion_label": "Li-on Battery"}), 201)
    foreign = _ok(client.post(f"{API}/accessories", headers=store_manager, json={
        "code": f"QF{run}", "name": "Foreign battery", "accessory_type": "Battery"}), 201)
    clip = _ok(client.post(f"{API}/accessories", headers=store_manager, json={
        "code": f"QC{run}", "name": "Belt clip", "accessory_type": "Belt Clip", "inclusion_label": "Belt Clip"}), 201)
    mid = model["product_id"]
    _ok(client.put(f"{API}/products/{mid}/compatibility", headers=store_manager,
                   json={"accessory_ids": [battery["product_id"], clip["product_id"]]}))
    _ok(client.put(f"{API}/products/{mid}/standard-set", headers=store_manager, json={"slots": [
        {"slot_type": "Battery", "label": "Li-on Battery", "default_accessory_id": battery["product_id"]},
        {"slot_type": "Belt Clip", "label": "Belt Clip", "default_accessory_id": clip["product_id"]}]}))
    options = _ok(client.get(f"{API}/products/{mid}/quote-options", headers=sales))

    def inclusion(slot, source="default", accessory=None):
        a = accessory or slot["default"]
        return {"slot_type": slot["slot_type"], "label": slot["label"], "inclusion_label": a["inclusion_label"],
                "product_id": a["product_id"], "product_code": a["product_code"], "name": a["name"], "qty": 1,
                "source": source}

    inclusions = [inclusion(s) for s in options["slots"]]
    radio = {"description": "Rental Charges for Walkie-talkie", "product_id": mid, "quantity": 2, "rate": 900,
             "duration": 12, "link_key": "L1", "inclusions": inclusions,
             "origin": {"source": "standard", "link_key": "L1", "default": {
                 "description": "Rental Charges for Walkie-talkie", "unit": "Nos", "rate": 900,
                 "inclusions": inclusions}}}
    kit = _ok(client.post(f"{API}/kits/{AMP_KIT}/expand", headers=sales, json={"units": 2, "link_key": "L1"}))
    kit_lines = [{**line, "link_key": "L1", "origin": {**line["origin"], "units": 2, "kit_name": kit["kit_name"]}}
                 for line in kit["lines"]]
    kit_lines[5] = {**kit_lines[5], "rate": None}  # installation rate left blank

    enquiry_id = _ok(client.post(f"{API}/enquiries/", headers=manager, json={
        "customer_name": "Zen Atlantis", "company_name": "Zen Atlantis", "phone_country_code": "+91", "phone": "98200 22222", "email": "buyer@example.com",
        "enquiry_type": "New Client", "enquiry_category": "Rental",
        "requirement": "Walkie-talkie and Amplifier"}), 201)["enquiry_id"]
    _ok(client.patch(f"{API}/enquiries/{enquiry_id}/assign", headers=manager,
                     json={"assigned_to_user_id": users["sales"]["id"]}))
    parts = [{"category": "Outright Sale", "title": kit["part_title"],
              "groups": [{"group_no": 1, "title": kit["kit_name"]}], "items": kit_lines},
             {"category": "Rental", "title": "Rental offer", "items": [radio]}]

    # An accessory that is not compatible with the model is refused.
    bad_radio = {**radio, "inclusions": [inclusion(options["slots"][0], "swapped", foreign)]}
    bad = client.post(f"{API}/quotations/", headers=sales, json={
        "enquiry_id": enquiry_id, "subject": "Radios", "parts": [parts[0], {**parts[1], "items": [bad_radio]}]})
    assert bad.status_code == 422 and "Foreign battery is not compatible" in bad.json()["detail"]

    q = _ok(client.post(f"{API}/quotations/", headers=sales, json={
        "enquiry_id": enquiry_id, "subject": "Radios", "parts": parts}), 201)
    qid = q["quotation_id"]
    a, b = q["parts"]
    assert [i["quantity"] for i in a["items"]] == [10, 300, 20, 8, 2, 2] or \
        [float(i["quantity"]) for i in a["items"]] == [10, 300, 20, 8, 2, 2]
    assert a["items"][5]["rate"] is None and float(a["items"][5]["line_total"]) == 0
    assert float(a["subtotal"]) == 42000 + 118500 + 8500 + 3400 + 7000
    assert [i["changed"] for i in a["items"]] == [False, False, False, False, False, True]
    assert a["items"][5]["changed_fields"] == ["rate"] and a["items"][0]["link_key"] == "L1"
    [line] = b["items"]
    assert line["inclusions_text"] == "along with Li-on Battery, Belt Clip" and line["changed"] is False
    assert line["origin"]["source"] == "standard"

    # A blank rate blocks Submit for approval and names the line.
    refused = client.post(f"{API}/quotations/{qid}/status", headers=sales, json={"status": "Pending Approval"})
    assert refused.status_code == 422 and refused.json()["detail"].startswith("Rate is blank on Part A 06.")

    # The clip is deactivated: the saved draft keeps it, and a swap records the change.
    _ok(client.post(f"{API}/accessories/{clip['product_id']}/deactivate", headers=store_manager))
    kit_lines[5] = {**kit_lines[5], "rate": 10000}
    swapped = {**radio, "inclusions": [inclusions[1]]}  # battery removed, clip kept
    edited = _ok(client.patch(f"{API}/quotations/{qid}", headers=sales, json={"parts": [
        {**parts[0], "part_id": a["part_id"], "items": kit_lines},
        {**parts[1], "part_id": b["part_id"], "items": [swapped]}]}))
    [line] = edited["parts"][1]["items"]
    assert line["changed_fields"] == ["inclusions"] and line["inclusions_text"] == "along with Belt Clip"
    assert edited["parts"][0]["items"][5]["changed"] is False
    history = _ok(client.get(f"{API}/quotations/{qid}/history", headers=sales))
    assert any("part_B.items" in (h.get("note") or "") for h in history)

    submitted = _ok(client.post(f"{API}/quotations/{qid}/status", headers=sales, json={"status": "Pending Approval"}))
    assert submitted["status"] == "Pending Approval"
