"""Product master (FAST_QUOTATION_BUILDER Phase 1, DD-010).

Reuses the legacy products / product_categories tables (migration 016). Active state
lives in the legacy `status` column ('Active'/'Inactive'). Every change is appended to
product_audit with the old and new values. Products are never hard-deleted.
"""
import io
import json
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.products.schemas import RENTAL_PERIOD_UNITS

MAX_IMPORT_BYTES = 15 * 1024 * 1024
DEFAULT_GST = Decimal("18")

# Excel columns, in export order. Import accepts them in any order, case-insensitive.
COLUMNS = ["category", "brand", "model_number", "name", "description", "unit",
           "sale_price", "rental_price", "rental_period_unit", "gst_rate", "active",
           "hsn_code", "sac_code", "rental_price_daily"]
REQUIRED = ("category", "brand", "model_number", "name")
HEADER_ALIASES = {"model": "model_number", "model_no": "model_number", "product_name": "name",
                  "gst": "gst_rate", "gst_%": "gst_rate", "rental_period": "rental_period_unit",
                  "status": "active", "hsn": "hsn_code", "sac": "sac_code",
                  "rental_price_per_day": "rental_price_daily", "daily_rental_price": "rental_price_daily"}
# Fields an update may change. Columns are fixed names, never user input.
EDITABLE = ("category_id", "brand", "model_number", "name", "description", "unit",
            "sale_price", "rental_price", "rental_period_unit", "gst_rate", "hsn_code", "sac_code",
            "deposit_per_unit", "rental_price_daily", "along_with_text")
# Money-like fields compared as decimals when deciding what changed.
DECIMAL_FIELDS = ("sale_price", "rental_price", "gst_rate", "deposit_per_unit", "rental_price_daily")

SELECT = """SELECT p.product_id, p.category_id, c.name AS category, p.product_code, p.brand,
    p.model_number, p.name, p.description, p.unit, p.sale_price, p.rental_price,
    p.rental_price_daily, p.rental_period_unit, p.gst_rate, p.hsn_code, p.sac_code, p.accessory_type, p.inclusion_label,
    p.catalogue_ref, p.status, p.created_at, p.updated_at,
    p.deposit_per_unit, c.deposit_per_unit AS category_deposit_per_unit,
    p.along_with_text, c.along_with_text AS category_along_with_text
    FROM products p LEFT JOIN product_categories c ON c.category_id = p.category_id"""


def _now():
    return datetime.now(timezone.utc)


def _num(value):
    return float(value) if value is not None else None


def _out(row):
    data = dict(row)
    data["product_id"] = str(data["product_id"])
    data["category_id"] = str(data["category_id"])
    for key in ("sale_price", "rental_price", "rental_price_daily", "gst_rate", "deposit_per_unit",
                "category_deposit_per_unit"):
        data[key] = _num(data.get(key))
    # 6d: the security deposit per unit used on Rental parts: the product's own value,
    # else its category's (Handset 5000, Base Station 8000, Amplifier 10000, others 0).
    data["deposit_amount"] = effective_deposit(data.get("deposit_per_unit"), data.get("category_deposit_per_unit"))
    # DD-021 (#18): the "along with" text the quotation form adds: the product's, else its category's.
    data["along_with"] = (data.get("along_with_text") or data.get("category_along_with_text") or "").strip() or None
    data["active"] = (data.pop("status", "Active") or "Active") == "Active"
    data["sale_price_missing"] = data["sale_price"] is None
    data["rental_price_missing"] = data["rental_price"] is None
    # DD-019: the daily price is optional, so it is not part of the price-missing filter.
    data["rental_price_daily_missing"] = data.get("rental_price_daily") is None
    return data


def effective_deposit(product_value, category_value) -> float:
    """6d: deposit per unit of a product: its override when set, else its category's."""
    if product_value is not None:
        return float(product_value)
    return float(category_value or 0)


def _json(value):
    return json.dumps(value, default=lambda v: float(v) if isinstance(v, Decimal) else str(v))


def _audit(db, product_id, action, actor, before, after):
    db.execute(text("""INSERT INTO product_audit
        (event_id, product_id, action, actor_id, occurred_at, before_data, after_data)
        VALUES (:event, :product, :action, :actor, :at, CAST(:before AS JSONB), CAST(:after AS JSONB))"""),
        {"event": str(uuid4()), "product": str(product_id), "action": action,
         "actor": str(actor["user_id"]), "at": _now(),
         "before": _json(before) if before is not None else None, "after": _json(after)})


def _valid_uuid(value):
    try:
        UUID(str(value))
        return True
    except ValueError:
        return False


def _fetch(db, product_id):
    if not _valid_uuid(product_id):
        return None
    return db.execute(text(SELECT + " WHERE p.product_id = :id"), {"id": str(product_id)}).mappings().first()


def _active_category(db, category_id):
    if not _valid_uuid(category_id):
        return None
    return db.execute(text("""SELECT category_id, name FROM product_categories
        WHERE category_id = :id AND status = 'Active'"""), {"id": str(category_id)}).mappings().first()


def _find_by_key(db, brand, model_number, exclude_id=None):
    row = db.execute(text("""SELECT product_id FROM products
        WHERE lower(brand) = lower(:brand) AND lower(model_number) = lower(:model)
        AND (CAST(:exclude AS uuid) IS NULL OR product_id <> CAST(:exclude AS uuid))
        ORDER BY created_at LIMIT 1"""),
        {"brand": brand, "model": model_number, "exclude": exclude_id}).mappings().first()
    return str(row["product_id"]) if row else None


def make_product_code(brand, model_number):
    code = re.sub(r"[^A-Z0-9]+", "-", f"{brand}-{model_number}".upper()).strip("-")
    return code[:100]


# ---------------------------------------------------------------------------
# Read
# ---------------------------------------------------------------------------

def _category_out(r):
    return {"category_id": str(r["category_id"]), "name": r["name"],
            "active": (r["status"] or "Active") == "Active",
            "deposit_per_unit": float(r.get("deposit_per_unit") or 0),
            "along_with_text": r.get("along_with_text")}


def list_categories(db: Session):
    rows = db.execute(text("""SELECT category_id, name, status, deposit_per_unit, along_with_text
        FROM product_categories ORDER BY name""")).mappings().all()
    return [_category_out(r) for r in rows]


def update_category(db: Session, category_id, data: dict, actor):
    """6d: Store Manager / Admin edit a category's security deposit per unit. Audited in
    product_category_audit with the old and new values. Quotations keep their snapshot."""
    if not _valid_uuid(category_id):
        raise HTTPException(404, "Category not found")
    before = db.execute(text("""SELECT category_id, name, status, deposit_per_unit, along_with_text
        FROM product_categories WHERE category_id = :id"""), {"id": str(category_id)}).mappings().first()
    if not before:
        raise HTTPException(404, "Category not found")
    before = dict(before)
    changes = {}
    value = data.get("deposit_per_unit")
    if value is not None and Decimal(str(value)) != Decimal(str(before.get("deposit_per_unit") or 0)):
        changes["deposit_per_unit"] = value
    # DD-021 (#18): the "along with" text; a blank value clears it.
    if "along_with_text" in data:
        text_value = (data.get("along_with_text") or "").strip() or None
        if text_value != (before.get("along_with_text") or None):
            changes["along_with_text"] = text_value
    if not changes:
        return _category_out(before)
    sets = ", ".join(f"{key} = :{key}" for key in changes)  # keys from the fixed list above
    db.execute(text(f"UPDATE product_categories SET {sets}, updated_at = :now WHERE category_id = :id"),
               {**changes, "now": _now(), "id": str(category_id)})
    action = "deposit_updated" if list(changes) == ["deposit_per_unit"] else "category_updated"
    db.execute(text("""INSERT INTO product_category_audit
        (event_id, category_id, action, actor_id, occurred_at, before_data, after_data)
        VALUES (:event, :category, :action, :actor, :at, CAST(:before AS JSONB), CAST(:after AS JSONB))"""),
        {"event": str(uuid4()), "category": str(category_id), "action": action, "actor": str(actor["user_id"]),
         "at": _now(),
         "before": _json({key: (before.get(key) or 0) if key == "deposit_per_unit" else before.get(key)
                          for key in changes}),
         "after": _json(changes)})
    db.commit()
    return _category_out({**before, **changes})


def category_history(db: Session, category_id):
    """6d: the audit trail of a category's deposit changes, newest first."""
    if not _valid_uuid(category_id):
        raise HTTPException(404, "Category not found")
    rows = db.execute(text("""SELECT a.event_id, a.action, a.actor_id, u.name AS actor_name,
        a.occurred_at, a.before_data, a.after_data
        FROM product_category_audit a LEFT JOIN users u ON u.user_id = a.actor_id
        WHERE a.category_id = :id ORDER BY a.occurred_at DESC"""), {"id": str(category_id)}).mappings().all()
    return [{**dict(r), "event_id": str(r["event_id"]), "actor_id": str(r["actor_id"])} for r in rows]


def list_products(db: Session, q=None, category_id=None, active=None, price_missing=None,
                  page=1, page_size=25, accessories=None):
    where, params = [], {}
    # DD-015: accessories=False hides accessories (they have their own screen), True shows only them.
    if accessories is True:
        where.append("p.accessory_type IS NOT NULL")
    elif accessories is False:
        where.append("p.accessory_type IS NULL")
    if q:
        where.append("""(p.brand ILIKE :q OR p.model_number ILIKE :q OR p.name ILIKE :q
            OR p.product_code ILIKE :q)""")
        params["q"] = f"%{q.strip()}%"
    if category_id:
        if not _valid_uuid(category_id):
            raise HTTPException(422, "category_id must be a UUID")
        where.append("p.category_id = :category_id")
        params["category_id"] = str(category_id)
    if active is not None:
        where.append("p.status = :status")
        params["status"] = "Active" if active else "Inactive"
    if price_missing is True:
        where.append("(p.sale_price IS NULL OR p.rental_price IS NULL)")
    elif price_missing is False:
        where.append("(p.sale_price IS NOT NULL AND p.rental_price IS NOT NULL)")
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    count = db.execute(text("SELECT COUNT(*) AS n FROM products p" + clause), params).mappings().first()
    params.update({"limit": page_size, "offset": (page - 1) * page_size})
    rows = db.execute(text(SELECT + clause + """ ORDER BY c.name, p.brand, p.model_number
        LIMIT :limit OFFSET :offset"""), params).mappings().all()
    return {"items": [_out(r) for r in rows], "total": int(count["n"]) if count else 0,
            "page": page, "page_size": page_size}


def search_products(db: Session, q=None, category_id=None, limit=10):
    """Quotation picker search (Phase 2): active products in active categories only.
    Model-number prefix matches first, then other prefix matches, then substring matches."""
    where = ["p.status = 'Active'", "c.status = 'Active'"]
    params = {"limit": limit}
    term = (q or "").strip()
    if term:
        where.append("""(p.brand ILIKE :q OR p.model_number ILIKE :q OR p.name ILIKE :q
            OR p.product_code ILIKE :q OR (p.brand || ' ' || p.model_number) ILIKE :q)""")
        params.update({"q": f"%{term}%", "prefix": f"{term}%"})
        order = """CASE WHEN p.model_number ILIKE :prefix THEN 0
            WHEN p.brand ILIKE :prefix OR p.name ILIKE :prefix OR p.product_code ILIKE :prefix
                 OR (p.brand || ' ' || p.model_number) ILIKE :prefix THEN 1
            ELSE 2 END, p.model_number"""
    else:
        order = "p.brand, p.model_number"
    if category_id:
        if not _valid_uuid(category_id):
            raise HTTPException(422, "category_id must be a UUID")
        where.append("p.category_id = :category_id")
        params["category_id"] = str(category_id)
    rows = db.execute(text(SELECT + " WHERE " + " AND ".join(where) + " ORDER BY " + order + " LIMIT :limit"),
                      params).mappings().all()
    return [_out(r) for r in rows]


def get_product(db: Session, product_id):
    row = _fetch(db, product_id)
    if not row:
        raise HTTPException(404, "Product not found")
    return _out(row)


def product_history(db: Session, product_id):
    if not _fetch(db, product_id):
        raise HTTPException(404, "Product not found")
    rows = db.execute(text("""SELECT a.event_id, a.action, a.actor_id, u.name AS actor_name,
        a.occurred_at, a.before_data, a.after_data
        FROM product_audit a LEFT JOIN users u ON u.user_id = a.actor_id
        WHERE a.product_id = :id ORDER BY a.occurred_at DESC"""), {"id": str(product_id)}).mappings().all()
    return [{**dict(r), "event_id": str(r["event_id"]), "actor_id": str(r["actor_id"])} for r in rows]


# ---------------------------------------------------------------------------
# Write (no hard delete)
# ---------------------------------------------------------------------------

def _insert(db, values, actor, action):
    category = _active_category(db, values["category_id"])
    if not category:
        raise HTTPException(400, "Unknown or inactive product category")
    if _find_by_key(db, values["brand"], values["model_number"]):
        raise HTTPException(409, "A product with this brand and model number already exists")
    code = values.get("product_code") or make_product_code(values["brand"], values["model_number"])
    if db.execute(text("SELECT 1 AS x FROM products WHERE product_code = :code"),
                  {"code": code}).mappings().first():
        raise HTTPException(409, f"Product code {code} already exists")
    product_id, now = str(uuid4()), _now()
    record = {
        "product_id": product_id, "category_id": str(category["category_id"]),
        "product_code": code, "brand": values["brand"], "model_number": values["model_number"],
        "name": values["name"], "description": values.get("description"),
        "unit": values.get("unit") or "Nos", "sale_price": values.get("sale_price"),
        "rental_price": values.get("rental_price"),
        "rental_price_daily": values.get("rental_price_daily"),
        "rental_period_unit": values.get("rental_period_unit") or "month",
        "gst_rate": values["gst_rate"] if values.get("gst_rate") is not None else DEFAULT_GST,
        "hsn_code": values.get("hsn_code"), "sac_code": values.get("sac_code"),
        "deposit_per_unit": values.get("deposit_per_unit"),
        "along_with_text": (values.get("along_with_text") or "").strip() or None,
        # DD-015: accessory fields, set only by the accessory master and its seed.
        "accessory_type": values.get("accessory_type"), "inclusion_label": values.get("inclusion_label"),
        "catalogue_ref": values.get("catalogue_ref"),
        "status": values.get("status") or "Active",
    }
    db.execute(text("""INSERT INTO products
        (product_id, category_id, product_code, brand, model_number, name, description, unit,
         sale_price, rental_price, rental_price_daily, rental_period_unit, gst_rate, hsn_code, sac_code,
         deposit_per_unit, along_with_text, accessory_type, inclusion_label, catalogue_ref, status, created_by, updated_by, created_at, updated_at)
        VALUES (:product_id, :category_id, :product_code, :brand, :model_number, :name, :description,
         :unit, :sale_price, :rental_price, :rental_price_daily, :rental_period_unit, :gst_rate, :hsn_code, :sac_code,
         :deposit_per_unit, :along_with_text, :accessory_type, :inclusion_label, :catalogue_ref, :status, :actor, :actor, :now, :now)"""), {**record, "actor": str(actor["user_id"]), "now": now})
    _audit(db, product_id, action, actor, None, record)
    return _out({**record, "category": category["name"], "created_at": now, "updated_at": now})


def _apply_update(db, before, changes, actor, action):
    """Write only the fields that actually change and audit old/new values."""
    before = dict(before)
    diff = {}
    for key, value in changes.items():
        old = before.get(key)
        if key in DECIMAL_FIELDS:
            same = (old is None and value is None) or (
                old is not None and value is not None and Decimal(str(old)) == Decimal(str(value)))
        elif key == "category_id":
            same = str(old) == str(value)
        else:
            same = old == value
        if not same:
            diff[key] = value
    if not diff:
        return _out(before)
    if "category_id" in diff:
        category = _active_category(db, diff["category_id"])
        if not category:
            raise HTTPException(400, "Unknown or inactive product category")
        before_category = before.get("category")
        before["category"] = category["name"]
    else:
        before_category = before.get("category")
    brand = diff.get("brand", before.get("brand"))
    model = diff.get("model_number", before.get("model_number"))
    if ("brand" in diff or "model_number" in diff) and _find_by_key(db, brand, model, str(before["product_id"])):
        raise HTTPException(409, "A product with this brand and model number already exists")
    sets = ", ".join(f"{key} = :{key}" for key in diff)
    db.execute(text(f"UPDATE products SET {sets}, updated_by = :actor, updated_at = :now WHERE product_id = :id"),
               {**diff, "actor": str(actor["user_id"]), "now": _now(), "id": str(before["product_id"])})
    old_values = {key: before.get(key) for key in diff}
    if "category_id" in diff:
        old_values["category"] = before_category
    _audit(db, before["product_id"], action, actor, old_values, diff)
    return _out({**before, **diff})


def create_product(db: Session, data: dict, actor):
    result = _insert(db, data, actor, "created")
    db.commit()
    return result


def update_product(db: Session, product_id, data: dict, actor):
    before = _fetch(db, product_id)
    if not before:
        raise HTTPException(404, "Product not found")
    changes = {key: value for key, value in data.items() if key in EDITABLE}
    for key in ("category_id", "brand", "model_number", "name", "unit", "rental_period_unit", "gst_rate"):
        if key in changes and changes[key] is None:
            raise HTTPException(422, f"{key} cannot be blank")
    result = _apply_update(db, before, changes, actor, "updated")
    db.commit()
    return result


def set_active(db: Session, product_id, active: bool, actor):
    before = _fetch(db, product_id)
    if not before:
        raise HTTPException(404, "Product not found")
    result = _apply_update(db, before, {"status": "Active" if active else "Inactive"},
                           actor, "activated" if active else "deactivated")
    db.commit()
    return result


# ---------------------------------------------------------------------------
# Excel import / export
# ---------------------------------------------------------------------------

def _header_key(value):
    key = re.sub(r"\s+", "_", str(value or "").strip().lower())
    return HEADER_ALIASES.get(key, key)


def read_xlsx(data: bytes):
    """Return [{"row": n, **cells}] from the first sheet. Blank rows are skipped."""
    from openpyxl import load_workbook

    if not data or len(data) > MAX_IMPORT_BYTES:
        raise HTTPException(413, "Import file must be between 1 byte and 15 MB")
    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:
        raise HTTPException(400, "The file is not a valid .xlsx workbook")
    sheet = workbook.worksheets[0]
    rows = sheet.iter_rows(values_only=True)
    header = [_header_key(cell) for cell in next(rows, ())]
    missing = [column for column in REQUIRED if column not in header]
    if missing:
        raise HTTPException(400, "Missing required column(s): " + ", ".join(missing))
    result = []
    for number, values in enumerate(rows, start=2):
        if not any(v not in (None, "") and str(v).strip() for v in values):
            continue
        result.append({"row": number, **{header[i]: values[i] for i in range(min(len(header), len(values)))
                                         if header[i] in COLUMNS}})
    workbook.close()
    return result


def _text(value):
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    value = str(value).strip()
    return value or None


def _decimal(value, field, errors, low=Decimal("0"), high=None):
    raw = _text(value)
    if raw is None:
        return None
    try:
        number = Decimal(raw.replace(",", ""))
    except InvalidOperation:
        errors.append(f"{field} must be a number")
        return None
    if not number.is_finite() or number < low or (high is not None and number > high):
        errors.append(f"{field} must be between {low} and {high}" if high is not None
                      else f"{field} must be {low} or more")
        return None
    return number.quantize(Decimal("0.01"))


def validate_row(raw: dict, categories: dict):
    """Clean one import row. `categories` maps lower(name) -> {category_id, name} (active only).

    Returns (values, errors). Optional cells left blank are omitted from `values`, so an
    update keeps the stored value and a create uses the default."""
    errors, values = [], {}
    for field in REQUIRED:
        value = _text(raw.get(field))
        if value is None:
            errors.append(f"{field} is required")
        else:
            values[field] = value
    for field, limit in (("brand", 100), ("model_number", 100), ("name", 255)):
        if field in values and len(values[field]) > limit:
            errors.append(f"{field} must be at most {limit} characters")
    if "category" in values:
        category = categories.get(values["category"].lower())
        if category:
            values["category_id"] = str(category["category_id"])
        else:
            errors.append(f"Unknown category '{values['category']}'")
    for field in ("description", "unit"):
        value = _text(raw.get(field))
        if value is not None:
            values[field] = value
    for field in ("hsn_code", "sac_code"):
        value = _text(raw.get(field))
        if value is not None:
            if len(value) > 20:
                errors.append(f"{field} must be at most 20 characters")
            else:
                values[field] = value
    for field in ("sale_price", "rental_price", "rental_price_daily"):
        number = _decimal(raw.get(field), field, errors)
        if number is not None:
            values[field] = number
    gst = _decimal(raw.get("gst_rate"), "gst_rate", errors, high=Decimal("28"))
    if gst is not None:
        values["gst_rate"] = gst
    period = _text(raw.get("rental_period_unit"))
    if period is not None:
        if period.lower() in RENTAL_PERIOD_UNITS:
            values["rental_period_unit"] = period.lower()
        else:
            errors.append("rental_period_unit must be one of " + ", ".join(RENTAL_PERIOD_UNITS))
    active = _text(raw.get("active"))
    if active is not None:
        flag = active.lower()
        if flag in ("yes", "y", "true", "1", "active"):
            values["status"] = "Active"
        elif flag in ("no", "n", "false", "0", "inactive"):
            values["status"] = "Inactive"
        else:
            errors.append("active must be Yes or No")
    return values, errors


def _active_categories(db):
    rows = db.execute(text("""SELECT category_id, name FROM product_categories
        WHERE status = 'Active'""")).mappings().all()
    return {r["name"].lower(): {"category_id": str(r["category_id"]), "name": r["name"]} for r in rows}


def import_rows(db: Session, raw_rows: list, dry_run: bool, actor):
    """Validate every row, then (unless dry_run) upsert by brand + model_number.

    All-or-nothing: if any row has an error, nothing is saved."""
    categories = _active_categories(db)
    results, plan, seen = [], [], {}
    for raw in raw_rows:
        values, errors = validate_row(raw, categories)
        key = (values.get("brand", "").lower(), values.get("model_number", "").lower())
        if "brand" in values and "model_number" in values:
            if key in seen:
                errors.append(f"Duplicate of row {seen[key]} (same brand and model_number)")
            else:
                seen[key] = raw["row"]
        existing = None
        if not errors:
            existing = _find_by_key(db, values["brand"], values["model_number"])
        status = "error" if errors else ("update" if existing else "create")
        results.append({"row": raw["row"], "status": status, "brand": values.get("brand"),
                        "model_number": values.get("model_number"), "name": values.get("name"),
                        "errors": errors})
        plan.append((status, existing, values))
    summary = {kind: sum(1 for r in results if r["status"] == kind) for kind in ("create", "update", "error")}
    saved = False
    if not dry_run and summary["error"] == 0 and results:
        try:
            for status, existing, values in plan:
                values = {k: v for k, v in values.items() if k != "category"}
                if status == "create":
                    _insert(db, values, actor, "imported_create")
                else:
                    before = _fetch(db, existing)
                    # brand + model_number are the (case-insensitive) match key: keep stored casing.
                    changes = {k: v for k, v in values.items()
                               if (k in EDITABLE or k == "status") and k not in ("brand", "model_number")}
                    _apply_update(db, before, changes, actor, "imported_update")
            db.commit()
            saved = True
        except Exception:
            db.rollback()
            raise
    return {"dry_run": dry_run, "saved": saved, "summary": summary, "rows": results}


def import_xlsx(db: Session, data: bytes, dry_run: bool, actor):
    return import_rows(db, read_xlsx(data), dry_run, actor)


def export_xlsx(db: Session):
    from openpyxl import Workbook

    rows = db.execute(text(SELECT + " ORDER BY c.name, p.brand, p.model_number")).mappings().all()
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Products"
    sheet.append(COLUMNS)
    for row in rows:
        sheet.append([row["category"], row["brand"], row["model_number"], row["name"], row["description"],
                      row["unit"], _num(row["sale_price"]), _num(row["rental_price"]),
                      row["rental_period_unit"], _num(row["gst_rate"]),
                      "Yes" if (row["status"] or "Active") == "Active" else "No",
                      row.get("hsn_code"), row.get("sac_code"), _num(row.get("rental_price_daily"))])
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()
