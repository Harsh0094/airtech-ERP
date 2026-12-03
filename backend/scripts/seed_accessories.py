"""Seed accessories, compatibility and standard sets from the product catalogue (DD-015).

Run from backend/ AFTER migration 021 and AFTER scripts/seed_products.py (the models):

    python scripts/seed_accessories.py --dry-run     # report only, saves nothing
    python scripts/seed_accessories.py               # save

What it does, from docs/Airtech_Product_Catalogue_Clean.xlsx:
  1. Accessories: every "Accessory" row of the Products sheet, plus the handset antennas
     (Spare Part rows whose Part Type is Antenna, needed by the Antenna slot). The Part Type
     gives the accessory type and the short "along with" label. Anything unmapped becomes
     type Other. No prices (a quotation never auto-fills a missing price).
     Upserted by catalogue_ref (the Product ID, e.g. P0010).
  2. Compatibility: the Compatibility sheet, model rows matched to the products created by
     seed_products.py (same brand / model mapping). Links are only added, never removed.
  3. Standard sets: for each Handset with no standard set yet, the slots Li-on Battery,
     Belt Clip, Antenna, Charger Adaptor, Charger Tray and Leather Carrying Case. A slot gets
     a default only when exactly one compatible accessory fits it. Otherwise it stays empty
     for the Store Manager. Existing standard sets are never touched.

Everything runs in one transaction. Every change is audited as the first active Admin.
"""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import sys

backend_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend_root))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from seed_products import DEFAULT_FILE, UNBRANDED, map_models  # noqa: E402

# Part Type (lower case) -> (accessory type, short label printed in "along with ...").
PART_TYPES = {
    "battery": ("Battery", "Li-on Battery"),
    "intrinsically safe battery": ("Battery", "Intrinsically Safe Battery"),
    "belt clip": ("Belt Clip", "Belt Clip"),
    "antenna": ("Antenna", "Antenna"),
    "charger adaptor": ("Charger", "Charger Adaptor"),
    "charger tray": ("Charger", "Charger Tray"),
    "charger usb cable": ("Charger", "Charger USB Cable"),
    "leather case": ("Carrying Case", "Leather Carrying Case"),
    "waterproof carrying case": ("Carrying Case", "Waterproof Carrying Case"),
    "fist mic": ("Earpiece/Headset", "Fist Mic"),
}
# Category fallback when the Part Type is unknown.
CATEGORY_TYPES = {"battery": "Battery", "charger": "Charger", "antenna": "Antenna", "audio": "Earpiece/Headset",
                  "power": "Power Supply", "housing & case": "Carrying Case"}

# Handset standard set: (slot type, slot label, accepted labels in order of preference).
STANDARD_SLOTS = [
    ("Battery", "Li-on Battery", ["Li-on Battery", "Intrinsically Safe Battery"]),
    ("Belt Clip", "Belt Clip", ["Belt Clip"]),
    ("Antenna", "Antenna", ["Antenna"]),
    ("Charger", "Charger Adaptor", ["Charger Adaptor"]),
    ("Charger", "Charger Tray", ["Charger Tray"]),
    ("Carrying Case", "Leather Carrying Case", ["Leather Carrying Case", "Waterproof Carrying Case"]),
]


def _clean(value):
    return str(value).strip() if value is not None else ""


def read_sheet(path, name):
    from openpyxl import load_workbook

    workbook = load_workbook(path, read_only=True, data_only=True)
    values = workbook[name].iter_rows(values_only=True)
    header = [_clean(h) for h in next(values)]
    rows = [dict(zip(header, row)) for row in values]
    workbook.close()
    return rows


def model_keys(model_rows):
    """Model ID -> {brand, model_number, device_type}, using the same mapping as seed_products."""
    rows = [r for r in model_rows if r.get("Model")]
    mapped, _ = map_models(rows)
    return {_clean(r.get("Model ID")): {"brand": m["brand"], "model_number": m["model_number"],
                                         "device_type": m["category"]}
            for r, m in zip(rows, mapped)}


def accessory_type_for(row):
    """(type, label, mapped) for a Products-sheet row. mapped=False means it fell back to Other."""
    part = _clean(row.get("Part Type")).lower()
    if part in PART_TYPES:
        return (*PART_TYPES[part], True)
    category = CATEGORY_TYPES.get(_clean(row.get("Category")).lower())
    label = _clean(row.get("Part Type")) or None
    return (category, label, True) if category else ("Other", label, False)


def wanted(row):
    item_type = _clean(row.get("Item Type")).lower()
    return item_type == "accessory" or (item_type == "spare part" and _clean(row.get("Part Type")).lower() == "antenna")


def map_accessories(product_rows, compat_rows, models):
    """Accessory rows to seed and the notes for the report."""
    from app.modules.products.service import make_product_code

    brands = defaultdict(set)
    for link in compat_rows:
        model = models.get(_clean(link.get("Model ID")))
        if model and model["brand"] != UNBRANDED:
            brands[_clean(link.get("Product ID"))].add(model["brand"])
    accessories, others = [], []
    for row in product_rows:
        ref = _clean(row.get("Product ID"))
        if not ref or not wanted(row):
            continue
        accessory_type, label, mapped = accessory_type_for(row)
        found = brands.get(ref, set())
        brand = next(iter(found)) if len(found) == 1 else "Generic"
        name = _clean(row.get("Product Name"))[:255]
        if not mapped:
            others.append(f"{ref} {name} (Part Type '{_clean(row.get('Part Type'))}')")
        unit = "Mtrs" if _clean(row.get("Unit")).lower() in ("metre", "meter", "mtrs", "mtr") else "Nos"
        accessories.append({"catalogue_ref": ref, "code": make_product_code(brand, ref), "brand": brand,
                            "model_number": ref, "name": name, "accessory_type": accessory_type,
                            "inclusion_label": label, "unit": unit})
    return accessories, others


def derive_slots(compatible):
    """Standard-set slots of one handset from its compatible accessories ({product_id, inclusion_label})."""
    slots, empty = [], []
    for slot_type, label, accepted in STANDARD_SLOTS:
        default = None
        for wanted_label in accepted:
            matches = [a for a in compatible if a.get("inclusion_label") == wanted_label]
            if len(matches) == 1:
                default = matches[0]["product_id"]
            if matches:
                break
        if default is None:
            empty.append(label)
        slots.append({"slot_type": slot_type, "label": label, "default_accessory_id": default, "qty": 1})
    return slots, empty


def run(db, path, actor):
    from sqlalchemy import text
    from app.modules.accessories import service
    from app.modules.products import service as products

    models = model_keys(read_sheet(path, "Models"))
    compat_rows = read_sheet(path, "Compatibility")
    accessories, others = map_accessories(read_sheet(path, "Products"), compat_rows, models)
    report = Counter()
    notes = {"other": others, "unmatched_models": [], "empty_slots": Counter(), "kept_sets": 0}

    # 1. Accessories, upserted by catalogue_ref (then by code).
    ids = {}
    for acc in accessories:
        row = db.execute(text("SELECT product_id FROM products WHERE catalogue_ref = :ref"),
                         {"ref": acc["catalogue_ref"]}).mappings().first()
        existing = str(row["product_id"]) if row else (service._find_code(db, acc["code"]) or {}).get("product_id")
        if existing:
            before = products._fetch(db, existing)
            if not before.get("accessory_type"):
                notes["unmatched_models"].append(f"{acc['catalogue_ref']}: code {acc['code']} is a product")
                continue
            changes = {k: acc[k] for k in ("name", "accessory_type", "inclusion_label", "unit", "catalogue_ref")
                       if acc.get(k) is not None}
            service._update_accessory(db, before, changes, actor, "imported_update")
            ids[acc["catalogue_ref"]] = str(existing)
            report["accessories updated or unchanged"] += 1
        else:
            created = service._create_accessory(db, acc, actor, "imported_create")
            ids[acc["catalogue_ref"]] = created["product_id"]
            report["accessories created"] += 1

    # 2. Models: match the products seeded by seed_products.py and stamp their catalogue_ref.
    model_ids = {}
    for ref, model in models.items():
        product_id = products._find_by_key(db, model["brand"], model["model_number"])
        if not product_id:
            notes["unmatched_models"].append(f"{ref}: {model['brand']} {model['model_number']} not in the product master")
            continue
        model_ids[ref] = product_id
        before = products._fetch(db, product_id)
        if not before.get("catalogue_ref"):
            products._apply_update(db, before, {"catalogue_ref": ref}, actor, "imported_update")

    # 3. Compatibility links (add only).
    per_model = defaultdict(list)
    for link in compat_rows:
        model_id = model_ids.get(_clean(link.get("Model ID")))
        accessory_id = ids.get(_clean(link.get("Product ID")))
        if model_id and accessory_id:
            per_model[model_id].append(accessory_id)
    for model_id, accessory_ids in per_model.items():
        added, _ = service._set_links(db, model_id, accessory_ids, actor, "imported", remove=False)
        report["compatibility links added"] += len(added)

    # 4. Standard sets for handsets that have none yet.
    for ref, model in models.items():
        model_id = model_ids.get(ref)
        if not model_id or model["device_type"].lower() != "handset":
            continue
        if service._slots(db, model_id):
            notes["kept_sets"] += 1
            continue
        compatible = [a for a in service._linked(db, model_id) if a["active"]]
        slots, empty = derive_slots(compatible)
        service._replace_slots(db, model_id, slots, actor, "seeded")
        report["standard sets created"] += 1
        report["slots with a default"] += len(slots) - len(empty)
        for label in empty:
            notes["empty_slots"][label] += 1
    return report, notes


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--file", default=str(DEFAULT_FILE))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    from sqlalchemy import text
    from app.db.session import SessionLocal

    if SessionLocal is None:
        sys.exit("DATABASE_URL is not configured")
    db = SessionLocal()
    try:
        actor = db.execute(text("""SELECT user_id FROM users WHERE role = 'Admin'
            AND lower(status) = 'active' ORDER BY created_at LIMIT 1""")).mappings().first()
        if not actor:
            sys.exit("No active Admin user. Run scripts/create_admin.py first.")
        report, notes = run(db, args.file, {"user_id": str(actor["user_id"])})
        if args.dry_run:
            db.rollback()
        else:
            db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    print("Dry run, nothing saved:" if args.dry_run else "Saved:")
    for key, value in report.items():
        print(f"  {key}: {value}")
    if notes["kept_sets"]:
        print(f"  standard sets kept (already set up): {notes['kept_sets']}")
    if notes["other"]:
        print(f"\nAccessories saved with type Other ({len(notes['other'])}), review on the Accessories screen:")
        for line in notes["other"]:
            print("  -", line)
    if notes["unmatched_models"]:
        print(f"\nNot matched ({len(notes['unmatched_models'])}):")
        for line in notes["unmatched_models"]:
            print("  -", line)
    if notes["empty_slots"]:
        print("\nStandard-set slots left empty (no single compatible accessory), fill them per model:")
        for label, count in notes["empty_slots"].most_common():
            print(f"  - {label}: {count} model(s)")


if __name__ == "__main__":
    main()
