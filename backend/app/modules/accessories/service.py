"""Accessory master, compatibility, standard sets and kits (DD-015).

Accessories are rows of `products` with an `accessory_type` (category Accessory, or
Installation for installation services). Their field changes reuse the product master
code and land in product_audit. Compatibility, standard-set and kit changes are written
to accessory_master_audit with the old and new values. Nothing is hard-deleted except
compatibility links and slots, which are replaced as a set and kept in the audit.

The `_...` functions do not commit, so scripts/seed_accessories.py can run them in one
transaction (and roll back on --dry-run). The public functions commit.
"""
import io
import re
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.modules.accessories import expand
from app.modules.accessories.schemas import ACCESSORY_TYPES
from app.modules.products import service as products

INSTALLATION = "Installation"
ACCESSORY_CATEGORY = "Accessory"
UNITS = ("Nos", "Mtrs")

# Accessory Excel columns, in export order. Import upserts by code.
COLUMNS = ["code", "name", "accessory_type", "brand", "unit", "sale_price", "rental_price",
           "hsn_code", "sac_code", "inclusion_label", "description", "active"]
REQUIRED = ("code", "name", "accessory_type")
ALIASES = {"type": "accessory_type", "accessory": "accessory_type", "hsn": "hsn_code", "sac": "sac_code",
           "label": "inclusion_label", "status": "active", "product_code": "code"}
LINK_COLUMNS = ["model_code", "accessory_code"]
LINK_ALIASES = {"model": "model_code", "accessory": "accessory_code"}

BRIEF = """SELECT p.product_id, p.product_code, p.name, p.accessory_type, p.inclusion_label, p.unit,
    p.sale_price, p.rental_price, p.hsn_code, p.sac_code, p.status FROM products p"""


def _now():
    return datetime.now(timezone.utc)


def _brief(row) -> dict:
    row = dict(row)
    return {"product_id": str(row["product_id"]), "product_code": row.get("product_code"),
            "name": row.get("name"), "accessory_type": row.get("accessory_type"),
            "inclusion_label": row.get("inclusion_label"), "unit": row.get("unit"),
            "sale_price": products._num(row.get("sale_price")),
            "rental_price": products._num(row.get("rental_price")),
            "hsn_code": row.get("hsn_code"), "sac_code": row.get("sac_code"),
            "active": (row.get("status") or "Active") == "Active"}


def _audit(db, entity, entity_id, action, actor, before, after):
    db.execute(text("""INSERT INTO accessory_master_audit
        (event_id, entity, entity_id, action, actor_id, occurred_at, before_data, after_data)
        VALUES (:event, :entity, :entity_id, :action, :actor, :at, CAST(:before AS JSONB), CAST(:after AS JSONB))"""),
        {"event": str(uuid4()), "entity": entity, "entity_id": str(entity_id), "action": action,
         "actor": str(actor["user_id"]), "at": _now(),
         "before": products._json(before) if before is not None else None, "after": products._json(after)})


def _uuid_or_422(value, field):
    if not products._valid_uuid(value):
        raise HTTPException(422, f"{field} must be a UUID")
    return str(value)


def _category_id(db, name):
    row = db.execute(text("""SELECT category_id FROM product_categories
        WHERE name = :name AND status = 'Active'"""), {"name": name}).mappings().first()
    if not row:
        raise HTTPException(400, f"Product category '{name}' is missing or inactive")
    return str(row["category_id"])


def _category_for(db, accessory_type):
    return _category_id(db, INSTALLATION if accessory_type == INSTALLATION else ACCESSORY_CATEGORY)


# ---------------------------------------------------------------------------
# Accessories
# ---------------------------------------------------------------------------

def _accessory_row(db, accessory_id):
    row = products._fetch(db, accessory_id)
    if not row or not row.get("accessory_type"):
        raise HTTPException(404, "Accessory not found")
    return row


def _model_row(db, model_id):
    row = products._fetch(db, model_id)
    if not row or row.get("accessory_type"):
        raise HTTPException(404, "Product not found")
    return row


def list_accessories(db: Session, q=None, accessory_type=None, active=None, page=1, page_size=25):
    where, params = ["p.accessory_type IS NOT NULL"], {}
    if q:
        where.append("(p.name ILIKE :q OR p.product_code ILIKE :q OR p.inclusion_label ILIKE :q)")
        params["q"] = f"%{q.strip()}%"
    if accessory_type:
        where.append("p.accessory_type = :type")
        params["type"] = accessory_type
    if active is not None:
        where.append("p.status = :status")
        params["status"] = "Active" if active else "Inactive"
    clause = " WHERE " + " AND ".join(where)
    count = db.execute(text("SELECT COUNT(*) AS n FROM products p" + clause), params).mappings().first()
    params.update({"limit": page_size, "offset": (page - 1) * page_size})
    rows = db.execute(text(products.SELECT + clause + """ ORDER BY p.accessory_type, p.name
        LIMIT :limit OFFSET :offset"""), params).mappings().all()
    return {"items": [products._out(r) for r in rows], "total": int(count["n"]) if count else 0,
            "page": page, "page_size": page_size}


def get_accessory(db: Session, accessory_id):
    return products._out(_accessory_row(db, accessory_id))


def _code(value):
    return re.sub(r"\s+", "-", str(value).strip().upper())[:100]


def _create_accessory(db, data: dict, actor, action="created"):
    code = _code(data["code"])
    values = {
        "category_id": _category_for(db, data["accessory_type"]),
        "product_code": code, "brand": data.get("brand") or "Generic", "model_number": code,
        "name": data["name"], "description": data.get("description"), "unit": data.get("unit") or "Nos",
        "sale_price": data.get("sale_price"), "rental_price": data.get("rental_price"),
        "hsn_code": data.get("hsn_code"), "sac_code": data.get("sac_code"),
        "accessory_type": data["accessory_type"], "inclusion_label": data.get("inclusion_label"),
        "catalogue_ref": data.get("catalogue_ref"), "status": data.get("status") or "Active",
    }
    return products._insert(db, values, actor, action)


def create_accessory(db: Session, data: dict, actor):
    result = _create_accessory(db, data, actor)
    db.commit()
    return result


ACCESSORY_EDITABLE = ("name", "accessory_type", "brand", "unit", "sale_price", "rental_price", "hsn_code",
                      "sac_code", "inclusion_label", "description", "status", "catalogue_ref")


def _update_accessory(db, before, data: dict, actor, action="updated"):
    changes = {k: v for k, v in data.items() if k in ACCESSORY_EDITABLE}
    for key in ("name", "accessory_type", "brand", "unit"):
        if key in changes and changes[key] is None:
            raise HTTPException(422, f"{key} cannot be blank")
    if changes.get("accessory_type") and changes["accessory_type"] != before.get("accessory_type"):
        changes["category_id"] = _category_for(db, changes["accessory_type"])
    return products._apply_update(db, before, changes, actor, action)


def update_accessory(db: Session, accessory_id, data: dict, actor):
    result = _update_accessory(db, _accessory_row(db, accessory_id), data, actor)
    db.commit()
    return result


def set_accessory_active(db: Session, accessory_id, active: bool, actor):
    """Deactivated accessories cannot be picked in new quotations. Saved quotations keep them."""
    _accessory_row(db, accessory_id)
    return products.set_active(db, accessory_id, active, actor)


def accessory_history(db: Session, accessory_id):
    _accessory_row(db, accessory_id)
    return products.product_history(db, accessory_id)


# ---------------------------------------------------------------------------
# Compatibility
# ---------------------------------------------------------------------------

def _linked(db, model_id):
    rows = db.execute(text(BRIEF + """ JOIN product_compatibility pc ON pc.accessory_product_id = p.product_id
        WHERE pc.model_product_id = :model ORDER BY p.accessory_type, p.name"""),
        {"model": str(model_id)}).mappings().all()
    return [_brief(r) for r in rows]


def get_compatibility(db: Session, model_id):
    _uuid_or_422(model_id, "product_id")
    _model_row(db, model_id)
    linked = _linked(db, model_id)
    return {"model_product_id": str(model_id), "verified": bool(linked), "accessories": linked}


def _accessories_by_id(db, ids):
    ids = [str(i) for i in ids]
    for value in ids:
        _uuid_or_422(value, "accessory id")
    if not ids:
        return {}
    rows = db.execute(text(BRIEF + " WHERE p.accessory_type IS NOT NULL AND CAST(p.product_id AS TEXT) IN :ids")
                      .bindparams(_expanding("ids")), {"ids": ids}).mappings().all()
    return {str(r["product_id"]): _brief(r) for r in rows}


def _expanding(name):
    return bindparam(name, expanding=True)


def _set_links(db, model_id, wanted_ids, actor, action, remove=True):
    """Make the model's links equal to wanted_ids (or add them when remove=False). Audited."""
    current = {a["product_id"]: a for a in _linked(db, model_id)}
    wanted = list(dict.fromkeys(str(i) for i in wanted_ids))
    found = _accessories_by_id(db, [i for i in wanted if i not in current])
    unknown = [i for i in wanted if i not in current and i not in found]
    if unknown:
        raise HTTPException(422, "Not an accessory: " + ", ".join(unknown))
    added = [i for i in wanted if i not in current]
    removed = [i for i in current if i not in wanted] if remove else []
    in_slots = set()
    if removed:
        rows = db.execute(text("""SELECT default_accessory_id FROM product_standard_slots
            WHERE model_product_id = :model AND default_accessory_id IS NOT NULL"""),
            {"model": str(model_id)}).mappings().all()
        in_slots = {str(r["default_accessory_id"]) for r in rows} & set(removed)
    if in_slots:
        names = ", ".join(current[i]["name"] for i in in_slots)
        raise HTTPException(409, f"Remove it from the standard set first: {names}")
    for accessory_id in added:
        db.execute(text("""INSERT INTO product_compatibility
            (model_product_id, accessory_product_id, created_by, created_at)
            VALUES (:model, :accessory, :actor, :now) ON CONFLICT DO NOTHING"""),
            {"model": str(model_id), "accessory": accessory_id, "actor": str(actor["user_id"]), "now": _now()})
    for accessory_id in removed:
        db.execute(text("""DELETE FROM product_compatibility
            WHERE model_product_id = :model AND accessory_product_id = :accessory"""),
            {"model": str(model_id), "accessory": accessory_id})
    if added or removed:
        code = lambda i: (current.get(i) or found.get(i) or {}).get("product_code") or i  # noqa: E731
        _audit(db, "compatibility", model_id, action, actor,
               {"accessories": sorted(code(i) for i in current)},
               {"accessories": sorted(code(i) for i in [*current, *added] if i not in removed),
                "added": sorted(code(i) for i in added), "removed": sorted(code(i) for i in removed)})
    return added, removed


def put_compatibility(db: Session, model_id, accessory_ids, actor):
    _uuid_or_422(model_id, "product_id")
    _model_row(db, model_id)
    _set_links(db, model_id, accessory_ids, actor, "updated")
    db.commit()
    return get_compatibility(db, model_id)


# ---------------------------------------------------------------------------
# Standard sets
# ---------------------------------------------------------------------------

def _slots(db, model_id):
    rows = db.execute(text("""SELECT s.slot_id, s.position, s.slot_type, s.label, s.qty,
            p.product_id, p.product_code, p.name, p.accessory_type, p.inclusion_label, p.unit,
            p.sale_price, p.rental_price, p.hsn_code, p.sac_code, p.status
        FROM product_standard_slots s LEFT JOIN products p ON p.product_id = s.default_accessory_id
        WHERE s.model_product_id = :model ORDER BY s.position"""), {"model": str(model_id)}).mappings().all()
    return [{"slot_id": str(r["slot_id"]), "position": r["position"], "slot_type": r["slot_type"],
             "label": r["label"], "qty": float(r["qty"]),
             "default_accessory": _brief(r) if r.get("product_id") else None} for r in rows]


def _set_response(model_id, slots):
    return {"model_product_id": str(model_id), "slots": slots,
            "inclusions_text": expand.inclusions_text(expand.slot_default_entries(slots))}


def get_standard_set(db: Session, model_id):
    _uuid_or_422(model_id, "product_id")
    _model_row(db, model_id)
    return _set_response(model_id, _slots(db, model_id))


def _replace_slots(db, model_id, slots: list[dict], actor, action):
    """Replace the model's slots. A default must be an active accessory of the slot's type and,
    when the model has compatibility rows, one of its compatible accessories."""
    linked = {a["product_id"] for a in _linked(db, model_id)}
    defaults = _accessories_by_id(db, [s["default_accessory_id"] for s in slots if s.get("default_accessory_id")])
    errors = []
    for number, slot in enumerate(slots, start=1):
        if slot["slot_type"] not in ACCESSORY_TYPES:
            errors.append(f"Slot {number}: unknown type {slot['slot_type']}")
        default_id = slot.get("default_accessory_id")
        if not default_id:
            continue
        default = defaults.get(str(default_id))
        if not default:
            errors.append(f"Slot {number}: the default is not an accessory")
        elif not default["active"]:
            errors.append(f"Slot {number}: {default['name']} is inactive")
        elif default["accessory_type"] != slot["slot_type"]:
            errors.append(f"Slot {number}: {default['name']} is a {default['accessory_type']}, not a {slot['slot_type']}")
        elif linked and str(default_id) not in linked:
            errors.append(f"Slot {number}: {default['name']} is not compatible with this model")
    if errors:
        raise HTTPException(422, "; ".join(errors))
    before = _slots(db, model_id)
    db.execute(text("DELETE FROM product_standard_slots WHERE model_product_id = :model"), {"model": str(model_id)})
    now = _now()
    for position, slot in enumerate(slots, start=1):
        db.execute(text("""INSERT INTO product_standard_slots
            (slot_id, model_product_id, position, slot_type, label, default_accessory_id, qty, created_at, updated_at)
            VALUES (:id, :model, :position, :type, :label, :default, :qty, :now, :now)"""),
            {"id": str(uuid4()), "model": str(model_id), "position": position, "type": slot["slot_type"],
             "label": slot["label"], "default": str(slot["default_accessory_id"]) if slot.get("default_accessory_id") else None,
             "qty": slot.get("qty") or 1, "now": now})

    def plain(rows):
        return [{"slot_type": s["slot_type"], "label": s["label"], "qty": float(s.get("qty") or 1),
                 "default": (s.get("default_accessory") or {}).get("product_code")} for s in rows]

    after = [{"slot_type": s["slot_type"], "label": s["label"], "qty": float(s.get("qty") or 1),
              "default": (defaults.get(str(s.get("default_accessory_id"))) or {}).get("product_code")}
             for s in slots]
    if plain(before) != after:
        _audit(db, "standard_set", model_id, action, actor, {"slots": plain(before)}, {"slots": after})


def put_standard_set(db: Session, model_id, slots: list[dict], actor):
    _uuid_or_422(model_id, "product_id")
    _model_row(db, model_id)
    _replace_slots(db, model_id, slots, actor, "updated")
    db.commit()
    return get_standard_set(db, model_id)


def model_history(db: Session, model_id):
    """Compatibility and standard-set changes of one model, newest first."""
    _uuid_or_422(model_id, "product_id")
    _model_row(db, model_id)
    return _history(db, ("compatibility", "standard_set"), model_id)


def _history(db, entities, entity_id):
    rows = db.execute(text("""SELECT a.event_id, a.entity, a.entity_id, a.action, a.actor_id,
            u.name AS actor_name, a.occurred_at, a.before_data, a.after_data
        FROM accessory_master_audit a LEFT JOIN users u ON u.user_id = a.actor_id
        WHERE a.entity IN :entities AND a.entity_id = :id ORDER BY a.occurred_at DESC""")
        .bindparams(_expanding("entities")), {"entities": list(entities), "id": str(entity_id)}).mappings().all()
    return [{**dict(r), "event_id": str(r["event_id"]), "entity_id": str(r["entity_id"]),
             "actor_id": str(r["actor_id"])} for r in rows]


# ---------------------------------------------------------------------------
# Kits
# ---------------------------------------------------------------------------

KIT_SELECT = """SELECT k.kit_id, k.name, k.applies_product_id, ap.name AS applies_product,
    k.applies_category_id, ac.name AS applies_category, k.target_sale_type, k.part_title,
    k.default_remark, k.status, k.created_at, k.updated_at
    FROM kits k LEFT JOIN products ap ON ap.product_id = k.applies_product_id
    LEFT JOIN product_categories ac ON ac.category_id = k.applies_category_id"""


def _kit_items(db, kit_id):
    rows = db.execute(text("""SELECT i.kit_item_id, i.product_id, i.qty_per_unit, i.unit, i.position,
            p.product_code, p.name, p.hsn_code, p.sac_code, p.sale_price, p.rental_price, p.status
        FROM kit_items i JOIN products p ON p.product_id = i.product_id
        WHERE i.kit_id = :kit ORDER BY i.position"""), {"kit": str(kit_id)}).mappings().all()
    return [{"kit_item_id": str(r["kit_item_id"]), "product_id": str(r["product_id"]),
             "product_code": r["product_code"], "name": r["name"], "qty_per_unit": float(r["qty_per_unit"]),
             "unit": r["unit"], "position": r["position"], "hsn_code": r["hsn_code"], "sac_code": r["sac_code"],
             "sale_price": products._num(r["sale_price"]), "rental_price": products._num(r["rental_price"]),
             "active": (r["status"] or "Active") == "Active"} for r in rows]


def _kit_out(db, row):
    data = dict(row)
    for key in ("kit_id", "applies_product_id", "applies_category_id"):
        data[key] = str(data[key]) if data.get(key) else None
    data["active"] = (data.pop("status", "Active") or "Active") == "Active"
    data["items"] = _kit_items(db, data["kit_id"])
    return data


def _kit_row(db, kit_id):
    if not products._valid_uuid(kit_id):
        raise HTTPException(404, "Kit not found")
    row = db.execute(text(KIT_SELECT + " WHERE k.kit_id = :id"), {"id": str(kit_id)}).mappings().first()
    if not row:
        raise HTTPException(404, "Kit not found")
    return row


def list_kits(db: Session, active=None):
    clause, params = "", {}
    if active is not None:
        clause, params = " WHERE k.status = :status", {"status": "Active" if active else "Inactive"}
    rows = db.execute(text(KIT_SELECT + clause + " ORDER BY k.name"), params).mappings().all()
    return [_kit_out(db, r) for r in rows]


def get_kit(db: Session, kit_id):
    return _kit_out(db, _kit_row(db, kit_id))


def _check_target(db, product_id, category_id):
    if product_id:
        _uuid_or_422(product_id, "applies_product_id")
        if not products._fetch(db, product_id):
            raise HTTPException(422, "applies_product_id is not a product")
    if category_id:
        _uuid_or_422(category_id, "applies_category_id")
        if not products._active_category(db, category_id):
            raise HTTPException(422, "applies_category_id is not an active category")


def _check_items(db, items):
    errors = []
    for number, item in enumerate(items, start=1):
        if not products._valid_uuid(item["product_id"]):
            errors.append(f"Item {number}: product_id must be a UUID")
            continue
        row = products._fetch(db, item["product_id"])
        if not row:
            errors.append(f"Item {number}: unknown product")
        elif (row.get("status") or "Active") != "Active":
            errors.append(f"Item {number}: {row['name']} is inactive")
    if errors:
        raise HTTPException(422, "; ".join(errors))


def _write_items(db, kit_id, items):
    for position, item in enumerate(items, start=1):
        product = products._fetch(db, item["product_id"])
        db.execute(text("""INSERT INTO kit_items (kit_item_id, kit_id, product_id, qty_per_unit, unit, position)
            VALUES (:id, :kit, :product, :qty, :unit, :position)"""),
            {"id": str(uuid4()), "kit": str(kit_id), "product": str(item["product_id"]),
             "qty": item["qty_per_unit"], "unit": item.get("unit") or (product or {}).get("unit") or "Nos",
             "position": position})


def _item_keys(items):
    """What makes two item lists equal: product, qty per unit and unit, in order."""
    return [(str(i["product_id"]), float(i["qty_per_unit"]), i.get("unit")) for i in items]


def _plain_items(items):
    """Kit items as logged: readable code, qty per unit and unit."""
    return [{"product_code": i.get("product_code") or str(i["product_id"]),
             "qty_per_unit": float(i["qty_per_unit"]), "unit": i.get("unit")} for i in items]


def create_kit(db: Session, data: dict, actor):
    _check_target(db, data.get("applies_product_id"), data.get("applies_category_id"))
    _check_items(db, data["items"])
    if db.execute(text("SELECT 1 AS x FROM kits WHERE lower(name) = lower(:name)"),
                  {"name": data["name"]}).mappings().first():
        raise HTTPException(409, "A kit with this name already exists")
    kit_id, now = str(uuid4()), _now()
    record = {"kit_id": kit_id, "name": data["name"], "applies_product_id": data.get("applies_product_id"),
              "applies_category_id": data.get("applies_category_id"),
              "target_sale_type": data.get("target_sale_type") or "Outright Sale",
              "part_title": data["part_title"], "default_remark": data.get("default_remark")}
    db.execute(text("""INSERT INTO kits (kit_id, name, applies_product_id, applies_category_id, target_sale_type,
            part_title, default_remark, status, created_by, updated_by, created_at, updated_at)
        VALUES (:kit_id, :name, :applies_product_id, :applies_category_id, :target_sale_type, :part_title,
            :default_remark, 'Active', :actor, :actor, :now, :now)"""),
        {**record, "actor": str(actor["user_id"]), "now": now})
    _write_items(db, kit_id, data["items"])
    _audit(db, "kit", kit_id, "created", actor, None, {**record, "items": _plain_items(_kit_items(db, kit_id))})
    db.commit()
    return get_kit(db, kit_id)


KIT_FIELDS = ("name", "applies_product_id", "applies_category_id", "target_sale_type", "part_title",
              "default_remark")


def update_kit(db: Session, kit_id, data: dict, actor):
    before = dict(_kit_row(db, kit_id))
    changes = {}
    for key in KIT_FIELDS:
        if key not in data:
            continue
        old = str(before[key]) if before.get(key) is not None and key.endswith("_id") else before.get(key)
        if data[key] != old:
            changes[key] = data[key]
    for key in ("name", "target_sale_type", "part_title"):
        if key in changes and not changes[key]:
            raise HTTPException(422, f"{key} cannot be blank")
    # Switching the target clears the other side, so exactly one stays set.
    if changes.get("applies_product_id"):
        changes.setdefault("applies_category_id", None)
    if changes.get("applies_category_id"):
        changes.setdefault("applies_product_id", None)
    product_id = changes.get("applies_product_id", before.get("applies_product_id"))
    category_id = changes.get("applies_category_id", before.get("applies_category_id"))
    if bool(product_id) == bool(category_id):
        raise HTTPException(422, "Give exactly one of applies_product_id or applies_category_id")
    _check_target(db, changes.get("applies_product_id"), changes.get("applies_category_id"))
    if "name" in changes and db.execute(text("""SELECT 1 AS x FROM kits
            WHERE lower(name) = lower(:name) AND kit_id <> :id"""),
            {"name": changes["name"], "id": str(kit_id)}).mappings().first():
        raise HTTPException(409, "A kit with this name already exists")
    old_items = _kit_items(db, kit_id)
    new_items = data.get("items")
    items_changed = new_items is not None and _item_keys(old_items) != _item_keys(
        [{**i, "unit": i.get("unit") or next((o["unit"] for o in old_items if o["product_id"] == str(i["product_id"])), None)}
         for i in new_items])
    if not changes and not items_changed:
        return _kit_out(db, before)
    if new_items is not None:
        _check_items(db, new_items)
    if changes:
        sets = ", ".join(f"{key} = :{key}" for key in changes)
        db.execute(text(f"UPDATE kits SET {sets}, updated_by = :actor, updated_at = :now WHERE kit_id = :id"),
                   {**changes, "actor": str(actor["user_id"]), "now": _now(), "id": str(kit_id)})
    old_values = {key: (str(before[key]) if before.get(key) is not None and key.endswith("_id") else before.get(key))
                  for key in changes}
    new_values = dict(changes)
    if items_changed:
        db.execute(text("DELETE FROM kit_items WHERE kit_id = :kit"), {"kit": str(kit_id)})
        _write_items(db, kit_id, new_items)
        old_values["items"] = _plain_items(old_items)
        new_values["items"] = _plain_items(_kit_items(db, kit_id))
    _audit(db, "kit", kit_id, "updated", actor, old_values, new_values)
    db.commit()
    return get_kit(db, kit_id)


def set_kit_active(db: Session, kit_id, active: bool, actor):
    before = _kit_row(db, kit_id)
    status = "Active" if active else "Inactive"
    if (before["status"] or "Active") != status:
        db.execute(text("UPDATE kits SET status = :status, updated_by = :actor, updated_at = :now WHERE kit_id = :id"),
                   {"status": status, "actor": str(actor["user_id"]), "now": _now(), "id": str(kit_id)})
        _audit(db, "kit", kit_id, "activated" if active else "deactivated", actor,
               {"status": before["status"]}, {"status": status})
        db.commit()
    return get_kit(db, kit_id)


def kit_history(db: Session, kit_id):
    _kit_row(db, kit_id)
    return _history(db, ("kit",), kit_id)


def expand_kit(db: Session, kit_id, units, link_key=None):
    kit = _kit_out(db, _kit_row(db, kit_id))
    if not kit["active"]:
        raise HTTPException(409, "This kit is inactive")
    lines, skipped = expand.expand_kit(kit, kit["items"], units, link_key)
    return {"kit_id": kit["kit_id"], "kit_name": kit["name"], "target_sale_type": kit["target_sale_type"],
            "part_title": kit["part_title"], "units": float(Decimal(str(units))), "lines": lines,
            "skipped": skipped}


# ---------------------------------------------------------------------------
# Quotation form options (Sales, read-only)
# ---------------------------------------------------------------------------

def _active_accessories(db, accessory_type=None):
    clause, params = "", {}
    if accessory_type:
        clause, params = " AND p.accessory_type = :type", {"type": accessory_type}
    rows = db.execute(text(BRIEF + " WHERE p.accessory_type IS NOT NULL AND p.status = 'Active'" + clause
                           + " ORDER BY p.accessory_type, p.name"), params).mappings().all()
    return [_brief(r) for r in rows]


def quote_options(db: Session, product_id):
    """Everything the quotation form needs when a model is picked (Phase 6c).

    When the model has no compatibility rows, every active accessory of the slot's type is
    offered and `verified` is false, so the form can warn instead of blocking."""
    _uuid_or_422(product_id, "product_id")
    product = products._fetch(db, product_id)
    if not product:
        raise HTTPException(404, "Product not found")
    linked = [a for a in _linked(db, product_id) if a["active"]]
    verified = bool(linked)
    pool = linked if verified else _active_accessories(db)
    slots = []
    for slot in _slots(db, product_id):
        default = slot["default_accessory"]
        slots.append({**{k: slot[k] for k in ("slot_id", "position", "slot_type", "label", "qty")},
                      "default": default if default and default["active"] else None,
                      "options": [a for a in pool if a["accessory_type"] == slot["slot_type"]]})
    rows = db.execute(text("""SELECT kit_id, name, target_sale_type, part_title FROM kits
        WHERE status = 'Active' AND (applies_product_id = :product OR applies_category_id = :category)
        ORDER BY name"""), {"product": str(product_id), "category": str(product["category_id"])}).mappings().all()
    entries = expand.slot_default_entries([{**s, "default_accessory": s["default"]} for s in slots])
    return {"product_id": str(product_id), "verified": verified, "slots": slots,
            "extras": [a for a in pool if a["accessory_type"] != INSTALLATION],
            "kits": [{**dict(r), "kit_id": str(r["kit_id"])} for r in rows],
            "inclusions_text": expand.inclusions_text(entries)}


def _source(item) -> str | None:
    origin = item.get("origin")
    origin = origin.model_dump() if hasattr(origin, "model_dump") else origin
    return (origin or {}).get("source")


def _pid(value) -> str | None:
    return str(value) if value else None


def validate_quote_lines(db: Session, items: list[dict], kept=frozenset()):
    """Save-time check of a quotation's lines (DD-015, Phase 6c). Read-only.

    - Every included accessory and every extra line (origin 'extra') must be compatible with
      its main line's model. The main line of an extra is the line with the same link_key
      that is not itself a kit or extra line. A model without active compatibility rows is
      unverified: the check is skipped for it, as quote-options offers every accessory.
    - Every included accessory, extra line and kit line must be active.
    - Products in `kept` (already on the stored draft, or copied from the quotation it was
      revised from) are exempt, so older quotations keep their accessories.
    Raises 422 with every problem in readable text."""
    kept = {str(k) for k in kept or ()}
    mains = {}
    for item in items:
        if item.get("link_key") and _source(item) not in ("kit", "extra") and item.get("product_id"):
            mains.setdefault(item["link_key"], item)

    checks = []  # (accessory id, model id or None, where)
    for item in items:
        model = _pid(item.get("product_id"))
        where = (item.get("description") or "").strip()[:60] or "a line"
        for inc in item.get("inclusions") or []:
            inc = inc.model_dump() if hasattr(inc, "model_dump") else inc
            if inc.get("product_id"):
                checks.append((_pid(inc["product_id"]), model, where))
        source = _source(item)
        if source == "extra" and model:
            main = mains.get(item.get("link_key"))
            checks.append((model, _pid(main.get("product_id")) if main else None, where))
        elif source == "kit" and model:
            checks.append((model, None, where))
    checks = [c for c in checks if c[0] not in kept]
    if not checks:
        return

    ids = sorted({c[0] for c in checks} | {c[1] for c in checks if c[1]})
    rows = db.execute(text("SELECT product_id, product_code, name, status FROM products "
                           "WHERE CAST(product_id AS TEXT) IN :ids").bindparams(_expanding("ids")),
                      {"ids": ids}).mappings().all()
    found = {str(r["product_id"]): dict(r) for r in rows}
    models = sorted({c[1] for c in checks if c[1]})
    links: dict[str, set] = {}
    if models:
        rows = db.execute(text("""SELECT pc.model_product_id, pc.accessory_product_id FROM product_compatibility pc
            JOIN products p ON p.product_id = pc.accessory_product_id
            WHERE p.status = 'Active' AND CAST(pc.model_product_id AS TEXT) IN :models""")
            .bindparams(_expanding("models")), {"models": models}).mappings().all()
        for r in rows:
            links.setdefault(str(r["model_product_id"]), set()).add(str(r["accessory_product_id"]))

    def name(pid):
        row = found.get(pid) or {}
        return row.get("name") or row.get("product_code") or pid

    errors = []
    for accessory, model, where in checks:
        row = found.get(accessory)
        if not row:
            errors.append(f"{where}: unknown accessory {accessory}")
        elif (row.get("status") or "Active") != "Active":
            errors.append(f"{where}: {name(accessory)} is inactive and cannot be added to a new line")
        elif model and links.get(model) and accessory not in links[model]:
            errors.append(f"{where}: {name(accessory)} is not compatible with {name(model)}")
    if errors:
        raise HTTPException(422, "; ".join(dict.fromkeys(errors)))


# ---------------------------------------------------------------------------
# Excel import / export
# ---------------------------------------------------------------------------

def _read_sheet(data: bytes, columns, required, aliases):
    from openpyxl import load_workbook

    if not data or len(data) > products.MAX_IMPORT_BYTES:
        raise HTTPException(413, "Import file must be between 1 byte and 15 MB")
    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:
        raise HTTPException(400, "The file is not a valid .xlsx workbook")
    rows = workbook.worksheets[0].iter_rows(values_only=True)
    header = []
    for cell in next(rows, ()):
        key = re.sub(r"\s+", "_", str(cell or "").strip().lower())
        header.append(aliases.get(key, key))
    missing = [c for c in required if c not in header]
    if missing:
        workbook.close()
        raise HTTPException(400, "Missing required column(s): " + ", ".join(missing))
    result = []
    for number, values in enumerate(rows, start=2):
        if not any(v not in (None, "") and str(v).strip() for v in values):
            continue
        result.append({"row": number, **{header[i]: values[i] for i in range(min(len(header), len(values)))
                                         if header[i] in columns}})
    workbook.close()
    return result


def validate_accessory_row(raw: dict):
    errors, values = [], {}
    for field in REQUIRED:
        value = products._text(raw.get(field))
        if value is None:
            errors.append(f"{field} is required")
        else:
            values[field] = value
    if "code" in values:
        values["code"] = _code(values["code"])
    if "accessory_type" in values:
        match = next((t for t in ACCESSORY_TYPES if t.lower() == values["accessory_type"].lower()), None)
        if match:
            values["accessory_type"] = match
        else:
            errors.append("accessory_type must be one of " + ", ".join(ACCESSORY_TYPES))
    if len(values.get("name", "")) > 255:
        errors.append("name must be at most 255 characters")
    for field in ("brand", "description", "inclusion_label"):
        value = products._text(raw.get(field))
        if value is not None:
            values[field] = value
    unit = products._text(raw.get("unit"))
    if unit is not None:
        match = next((u for u in UNITS if u.lower() == unit.lower()), None)
        if match:
            values["unit"] = match
        else:
            errors.append("unit must be Nos or Mtrs")
    for field in ("hsn_code", "sac_code"):
        value = products._text(raw.get(field))
        if value is not None:
            if len(value) > 20:
                errors.append(f"{field} must be at most 20 characters")
            else:
                values[field] = value
    for field in ("sale_price", "rental_price"):
        number = products._decimal(raw.get(field), field, errors)
        if number is not None:
            values[field] = number
    active = products._text(raw.get("active"))
    if active is not None:
        flag = active.lower()
        if flag in ("yes", "y", "true", "1", "active"):
            values["status"] = "Active"
        elif flag in ("no", "n", "false", "0", "inactive"):
            values["status"] = "Inactive"
        else:
            errors.append("active must be Yes or No")
    return values, errors


def _find_code(db, code):
    row = db.execute(text("""SELECT product_id, accessory_type FROM products
        WHERE upper(product_code) = upper(:code) LIMIT 1"""), {"code": code}).mappings().first()
    return dict(row) if row else None


def import_accessories(db: Session, data: bytes, dry_run: bool, actor):
    """All-or-nothing upsert by code. Blank optional cells keep the stored value."""
    results, plan, seen = [], [], {}
    for raw in _read_sheet(data, COLUMNS, REQUIRED, ALIASES):
        values, errors = validate_accessory_row(raw)
        code = values.get("code")
        if code:
            if code in seen:
                errors.append(f"Duplicate of row {seen[code]} (same code)")
            else:
                seen[code] = raw["row"]
        existing = _find_code(db, code) if code and not errors else None
        if existing and not existing.get("accessory_type"):
            errors.append(f"{code} is a product, not an accessory")
        status = "error" if errors else ("update" if existing else "create")
        results.append({"row": raw["row"], "status": status, "code": code, "name": values.get("name"),
                        "errors": errors})
        plan.append((status, existing, values))
    summary = {kind: sum(1 for r in results if r["status"] == kind) for kind in ("create", "update", "error")}
    saved = False
    if not dry_run and summary["error"] == 0 and results:
        try:
            for status, existing, values in plan:
                if status == "create":
                    _create_accessory(db, values, actor, "imported_create")
                else:
                    _update_accessory(db, products._fetch(db, existing["product_id"]),
                                      {k: v for k, v in values.items() if k != "code"}, actor, "imported_update")
            db.commit()
            saved = True
        except Exception:
            db.rollback()
            raise
    return {"dry_run": dry_run, "saved": saved, "summary": summary, "rows": results}


def _workbook_bytes(title, header, rows):
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = title
    sheet.append(header)
    for row in rows:
        sheet.append(row)
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def export_accessories(db: Session):
    rows = db.execute(text(products.SELECT + " WHERE p.accessory_type IS NOT NULL ORDER BY p.accessory_type, p.name")
                      ).mappings().all()
    return _workbook_bytes("Accessories", COLUMNS, [[
        r["product_code"], r["name"], r["accessory_type"], r["brand"], r["unit"], products._num(r["sale_price"]),
        products._num(r["rental_price"]), r.get("hsn_code"), r.get("sac_code"), r.get("inclusion_label"),
        r.get("description"), "Yes" if (r["status"] or "Active") == "Active" else "No"] for r in rows])


def export_compatibility(db: Session):
    rows = db.execute(text("""SELECT m.product_code AS model_code, a.product_code AS accessory_code
        FROM product_compatibility pc JOIN products m ON m.product_id = pc.model_product_id
        JOIN products a ON a.product_id = pc.accessory_product_id
        ORDER BY m.product_code, a.product_code""")).mappings().all()
    return _workbook_bytes("Compatibility", LINK_COLUMNS, [[r["model_code"], r["accessory_code"]] for r in rows])


def import_compatibility(db: Session, data: bytes, dry_run: bool, actor):
    """All-or-nothing. Adds the listed links. Existing links are kept and never removed here."""
    results, per_model, seen = [], {}, set()
    for raw in _read_sheet(data, LINK_COLUMNS, LINK_COLUMNS, LINK_ALIASES):
        errors = []
        model_code = products._text(raw.get("model_code"))
        accessory_code = products._text(raw.get("accessory_code"))
        model = _find_code(db, model_code) if model_code else None
        accessory = _find_code(db, accessory_code) if accessory_code else None
        if not model_code or not accessory_code:
            errors.append("model_code and accessory_code are required")
        if model_code and (not model or model.get("accessory_type")):
            errors.append(f"Unknown model {model_code}")
        if accessory_code and (not accessory or not accessory.get("accessory_type")):
            errors.append(f"Unknown accessory {accessory_code}")
        status = "error"
        if not errors:
            pair = (str(model["product_id"]), str(accessory["product_id"]))
            exists = pair in seen or bool(db.execute(text("""SELECT 1 AS x FROM product_compatibility
                WHERE model_product_id = :m AND accessory_product_id = :a"""),
                {"m": pair[0], "a": pair[1]}).mappings().first())
            seen.add(pair)
            status = "exists" if exists else "create"
            if not exists:
                per_model.setdefault(pair[0], []).append(pair[1])
        results.append({"row": raw["row"], "status": status, "model_code": model_code,
                        "accessory_code": accessory_code, "errors": errors})
    summary = {kind: sum(1 for r in results if r["status"] == kind) for kind in ("create", "exists", "error")}
    saved = False
    if not dry_run and summary["error"] == 0 and per_model:
        try:
            for model_id, accessory_ids in per_model.items():
                _set_links(db, model_id, accessory_ids, actor, "imported", remove=False)
            db.commit()
            saved = True
        except Exception:
            db.rollback()
            raise
    return {"dry_run": dry_run, "saved": saved, "summary": summary, "rows": results}
