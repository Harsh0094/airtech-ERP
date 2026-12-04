from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID, uuid4
from datetime import datetime, timedelta, timezone
import json
import re

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.activities import outcomes as follow_up_rules
from app.modules.activities.service import cancel_scheduled_follow_ups, schedule_follow_up
from app.modules.auth.names import add_names
from app.modules.auth.scoping import is_store, store_quotation_clause
from app.modules.configuration.service import get_config_value
from app.modules.enquiries.service import mark_enquiry_lost, sync_enquiry_status
from app.modules.quotation_terms import engine as terms_engine
from app.modules.quotation_terms.engine import build_quotation_terms, snapshot_for
from app.modules.quotations import letter
from app.modules.quotations import scope as scope_of_work
from app.modules.quotations import parts as quotation_parts
from app.modules.quotations.schemas import SentConfirmation


Q = Decimal("0.01")


def list_approval_rules(db):
    return [dict(row) for row in db.execute(text("""SELECT * FROM quotation_approval_rules
        ORDER BY priority,created_at""")).mappings()]


def save_approval_rule(db, payload, rule_id=None, actor=None):
    rule_id = str(rule_id or uuid4())
    data = payload.model_dump(mode="json")
    db.execute(text("""INSERT INTO quotation_approval_rules
        (rule_id,name,priority,enabled,minimum_amount,maximum_amount,categories,customer_ids,requires_approval,updated_by,created_at,updated_at)
        VALUES (:id,:name,:priority,:enabled,:minimum,:maximum,CAST(:categories AS JSONB),CAST(:customers AS JSONB),:requires,:actor,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)
        ON CONFLICT(rule_id) DO UPDATE SET name=:name,priority=:priority,enabled=:enabled,minimum_amount=:minimum,
            maximum_amount=:maximum,categories=CAST(:categories AS JSONB),customer_ids=CAST(:customers AS JSONB),
            requires_approval=:requires,updated_by=:actor,updated_at=CURRENT_TIMESTAMP"""), {
        "id": rule_id, "name": data["name"], "priority": data["priority"], "enabled": data["enabled"],
        "minimum": data["minimum_amount"], "maximum": data["maximum_amount"],
        "categories": json.dumps(data["categories"]), "customers": json.dumps(data["customer_ids"]),
        "requires": data["requires_approval"], "actor": str(actor["user_id"]),
    })
    db.commit()
    return dict(db.execute(text("SELECT * FROM quotation_approval_rules WHERE rule_id=:id"), {"id": rule_id}).mappings().first())


def disable_approval_rule(db, rule_id, actor):
    row = db.execute(text("""UPDATE quotation_approval_rules SET enabled=FALSE,updated_by=:actor,updated_at=CURRENT_TIMESTAMP
        WHERE rule_id=:id RETURNING *"""), {"id": str(rule_id), "actor": str(actor["user_id"])}).mappings().first()
    if row:
        db.commit()
    return dict(row) if row else None


def _approval_rule_for(db, quote):
    rules = db.execute(text("SELECT * FROM quotation_approval_rules WHERE enabled=TRUE ORDER BY priority,created_at")).mappings()
    amount = Decimal(str(quote.get("total_amount") or 0))
    for raw in rules:
        rule = dict(raw)
        categories = rule["categories"] if isinstance(rule["categories"], list) else json.loads(rule["categories"] or "[]")
        customers = rule["customer_ids"] if isinstance(rule["customer_ids"], list) else json.loads(rule["customer_ids"] or "[]")
        if rule["minimum_amount"] is not None and amount < Decimal(str(rule["minimum_amount"])):
            continue
        if rule["maximum_amount"] is not None and amount > Decimal(str(rule["maximum_amount"])):
            continue
        # DD-014: a rule's sale types match when any part has one of them.
        sale_types = {p.get("category") for p in quote.get("parts") or []} or {quote.get("category")}
        if categories and not sale_types & set(categories):
            continue
        if customers and str(quote.get("customer_id")) not in {str(customer) for customer in customers}:
            continue
        return rule
    return None


def money(v):
    return Decimal(str(v or 0)).quantize(Q, rounding=ROUND_HALF_UP)


def _json(v):
    return json.dumps(v if v is not None else [])


def _dict(row):
    return dict(row) if row else None


def _decode_json_value(value, default=None):
    """Accept JSON text or values already decoded by the PostgreSQL driver."""
    if value is None:
        return [] if default is None else default
    if isinstance(value, (list, dict)):
        return value
    if isinstance(value, (str, bytes, bytearray)):
        if not value:
            return [] if default is None else default
        return json.loads(value)
    return [] if default is None else default


def _fetch(db, qid):
    h = db.execute(
        text("SELECT * FROM quotations WHERE quotation_id=:id"),
        {"id": qid},
    ).mappings().first()

    if not h:
        return None

    h = dict(h)

    # Derive latest revision from the quotation-number family, so existing
    # records with stale flags are returned correctly without a schema change.
    base_number = re.sub(r"-R\d+$", "", str(h.get("quotation_number") or ""))
    family = db.execute(
        text(
            """
            SELECT MAX(revision) AS latest_revision
            FROM quotations
            WHERE quotation_number=:base
               OR quotation_number LIKE :revision_pattern
            """
        ),
        {
            "base": base_number,
            "revision_pattern": base_number + "-R%",
        },
    ).mappings().first()
    if family and family.get("latest_revision") is not None:
        h["is_latest_revision"] = (
            int(h.get("revision") or 1) == int(family["latest_revision"])
        )

    # DD-017 (BUG-04): a line's category is not stored. It is read from the linked product
    # (no migration), so it survives save, reopen and revision. Free-text lines have none.
    h["items"] = [
        dict(x)
        for x in db.execute(
            text(
                "SELECT qi.*, p.category_id AS category_id, pc.name AS category_name "
                "FROM quotation_items qi "
                "LEFT JOIN products p ON CAST(p.product_id AS TEXT)=CAST(qi.product_id AS TEXT) "
                "LEFT JOIN product_categories pc ON pc.category_id=p.category_id "
                "WHERE qi.quotation_id=:id ORDER BY qi.position,qi.item_id"
            ),
            {"id": qid},
        ).mappings()
    ]

    h["terms"] = _decode_json_value(h.get("terms_json"), [])
    h["master_terms_snapshot"] = _decode_json_value(h.get("master_terms_snapshot"), {}) or None
    # DD-013: older quotations stored plain strings, newer ones {text, damage_table?, table_note?}.
    h["scope_clauses"] = scope_of_work.normalize_clauses(_decode_json_value(h.get("scope_json"), []))
    h["attendees"] = [str(a) for a in (_decode_json_value(h.get("attendees"), []) or [])]
    for item in h["items"]:
        item["locations"] = [str(v) for v in (_decode_json_value(item.get("locations"), []) or [])]
        item["group_no"] = int(item.get("group_no") or 1)
        # DD-015 (6c): included accessories, origin snapshot and the "changed" tag.
        item["inclusions"] = [dict(i) for i in (_decode_json_value(item.get("inclusions"), []) or [])
                              if isinstance(i, dict)]
        origin = _decode_json_value(item.get("origin"), None)
        item["origin"] = origin if isinstance(origin, dict) else None
        item["changed_fields"] = quotation_parts.line_changes(item)
        item["changed"] = bool(item["changed_fields"])
        item["inclusions_text"] = quotation_parts.inclusions_text(item["inclusions"])

    # DD-014: the parts, each with its own items. A quotation without part rows is one part.
    part_rows = [
        dict(x)
        for x in db.execute(
            text("SELECT * FROM quotation_parts WHERE quotation_id=:id ORDER BY position"),
            {"id": qid},
        ).mappings()
    ]
    h["parts"] = _assemble_parts(h, part_rows)

    return h


def _assemble_parts(h, rows):
    """Decode stored part rows and hand each its items (items without a known part go to
    Part A). With no rows, the header is the single part (part_id = quotation_id, the id
    migration 020 gives backfilled parts)."""
    items = h.get("items") or []
    if not rows:
        part = quotation_parts.legacy_part(h, items)
        part["part_id"] = str(h["quotation_id"])
        parts = [part]
    else:
        parts = []
        for row in rows:
            position = int(row.get("position") or len(parts) + 1)
            parts.append({
                "part_id": str(row["part_id"]),
                "position": position,
                "letter": quotation_parts.letter(position),
                "category": row.get("category"),
                "title": row.get("title"),
                "show_tax": bool(row.get("show_tax")) if row.get("show_tax") is not None else True,
                "note": row.get("note"),
                "groups": _decode_json_value(row.get("groups"), []) or [],
                **{k: row.get(k) for k in ("tax_percent", "freight", "security_deposit")},
                **{k: row.get(k) for k in quotation_parts.TOTAL_FIELDS},
                "terms": _decode_json_value(row.get("terms_json"), []),
                "payment_terms": row.get("payment_terms"),
                "billing_terms": row.get("billing_terms"),
                "master_terms_snapshot": _decode_json_value(row.get("master_terms_snapshot"), {}) or None,
                "scope_clauses": scope_of_work.normalize_clauses(_decode_json_value(row.get("scope_json"), [])),
                "scope_subtitle": row.get("scope_subtitle"),
                # 6d: the computed security deposit and whether Sales overrode it.
                "deposit_computed": row.get("deposit_computed"),
                "deposit_overridden": bool(row.get("deposit_overridden")),
                # DD-019: the unit new Rental lines start with. None = month.
                "duration_unit": row.get("duration_unit"),
                # DD-021: "auto" / "none" on Rental parts. NULL (saved before DD-021) = auto.
                "deposit_mode": row.get("deposit_mode"),
                "items": [],
            })
        by_id = {p["part_id"]: p for p in parts}
        for item in items:
            by_id.get(str(item.get("part_id") or ""), parts[0])["items"].append(item)
    for part in parts:
        part["deposit_changed"] = quotation_parts.deposit_changed(part)
        part["groups"] = quotation_parts.normalize_groups(part["groups"], part["items"])
        part["item_numbers"] = quotation_parts.item_numbers(part["items"])
        for item, number in zip(part["items"], part["item_numbers"]):
            item["part_letter"] = part["letter"]
            item["sr"] = number
    return parts


def _last_submission(approval_history):
    """The latest 'Submitted' entry of a quotation's approval history (DD-008), or None."""
    for entry in reversed(approval_history or []):
        if isinstance(entry, dict) and entry.get("decision") == "Submitted":
            return entry
    return None


def present_quotation(db, q):
    """Response copy of a quotation with approver names and the submitter (F2, DD-008). Read-only."""
    if not q:
        return q
    out = dict(q)
    history = _decode_json_value(q.get("approval_history"), [])
    history = [dict(entry) for entry in history if isinstance(entry, dict)] if isinstance(history, list) else []
    if history:
        add_names(db, {"approval_history": history}, (), {"approval_history": ("actor_id",)})
    out["approval_history"] = history
    submitted = _last_submission(history)
    out["submitted_by_user_id"] = submitted.get("actor_id") if submitted else None
    out["submitted_by_name"] = submitted.get("actor_name") if submitted else None
    out["next_follow_up_at"] = next_follow_up_for(db, q.get("quotation_id"))
    out["attendee_names"] = letter.attendee_names(db, q.get("attendees"))
    # DD-017: an Outlook draft waiting for "Mark as sent".
    out["outlook_draft"] = pending_outlook_draft(db, q)
    return out


def next_follow_up_for(db, qid):
    """F18: the earliest still-scheduled Follow-up created for this quotation (DD-007), or None."""
    if not qid:
        return None
    return db.execute(text("""SELECT MIN(starts_at) FROM sales_activities
        WHERE activity_type='Follow-up' AND status='Scheduled' AND details->>'quotation_id'=:qid"""),
        {"qid": str(qid)}).scalar()


def _totals(items, freight, tax_percent, security_deposit=0):
    subtotal = money(
        sum(
            (
                Decimal(str(i["quantity"]))
                * quotation_parts.rate_or_zero(i.get("rate"))
                * Decimal(str(i.get("duration") or 1))
                for i in items
            ),
            Decimal("0"),
        )
    )

    freight = money(freight)
    taxable = money(subtotal + freight)
    tax = money(taxable * Decimal(str(tax_percent)) / Decimal("100"))

    total = money(
        taxable + money(security_deposit) + tax
    )

    return subtotal, taxable, tax, total


def _check_products(db, items):
    """Every product_id on a line must exist in the product master (Phase 2).
    Inactive products are accepted so an older draft can still be saved."""
    ids = sorted({str(i["product_id"]) for i in items if i.get("product_id")})
    if not ids:
        return
    found = {
        str(r["product_id"])
        for r in db.execute(
            text("SELECT product_id FROM products WHERE CAST(product_id AS text) = ANY(:ids)"),
            {"ids": ids},
        ).mappings().all()
    }
    missing = [i for i in ids if i not in found]
    if missing:
        raise HTTPException(status_code=422, detail="Unknown product: " + ", ".join(missing))


def _kept_products(parts) -> set[str]:
    """Product ids already on a stored draft (its lines and their inclusions). A revision
    draft holds the lines copied from the quotation it was revised from. These stay
    accepted even when the master has since deactivated them or dropped the link."""
    kept = set()
    for part in parts or []:
        for item in part.get("items") or []:
            if item.get("product_id"):
                kept.add(str(item["product_id"]))
            kept.update(str(i["product_id"]) for i in item.get("inclusions") or [] if i.get("product_id"))
    return kept


def _check_accessories(db, parts, kept=frozenset()):
    """DD-015 (6c): inclusions, extra lines and kit lines must be active, and inclusions and
    extras compatible with their main line's model (skipped for an unverified model)."""
    from app.modules.accessories.service import validate_quote_lines
    validate_quote_lines(db, [item for part in parts for item in part.get("items") or []], kept)


_ITEM_DEFAULTS = {"group_no": 1, "hsn_code": None, "sac_code": None, "remark": None,
                  "locations_title": None, "locations": [], "inclusions": [], "origin": None,
                  "link_key": None, "deposit_per_unit": None, "duration_unit": None, "note": None}


def _json_safe(value):
    """JSON form of a snapshot: UUIDs become text and Decimals plain numbers."""
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, UUID):
        return str(value)
    return value


def _insert_items(db, qid, items, part_id=None):
    for n, item in enumerate(items, 1):
        d = dict(item.model_dump() if hasattr(item, "model_dump") else item)
        for key, default in _ITEM_DEFAULTS.items():
            if d.get(key) is None:
                d[key] = default
        d["locations"] = json.dumps(list(d["locations"] or []))
        # DD-015 (6c): snapshot columns. Revision copies pass the stored values through.
        d["inclusions"] = json.dumps(_json_safe(list(d["inclusions"] or [])))
        d["origin"] = json.dumps(_json_safe(d["origin"])) if d.get("origin") else None
        d["part_id"] = str(part_id) if part_id else None
        # Stored rows passed through by a revision copy carry their old ids.
        d.pop("item_id", None)
        # product_id links the line to the product master. Revision copies pass the
        # stored rows through, so the link is kept.
        d["product_id"] = str(d["product_id"]) if d.get("product_id") else None

        line = quotation_parts.line_total(d)

        db.execute(
            text(
                """
                INSERT INTO quotation_items (
                    item_id,
                    quotation_id,
                    description,
                    product_id,
                    product_code,
                    product_name,
                    quantity,
                    unit,
                    rate,
                    rate_unit,
                    duration,
                    payment_terms,
                    billing_terms,
                    line_total,
                    position,
                    part_id,
                    group_no,
                    hsn_code,
                    sac_code,
                    remark,
                    locations_title,
                    locations,
                    inclusions,
                    origin,
                    link_key,
                    deposit_per_unit,
                    duration_unit,
                    note
                )
                VALUES (
                    :id,
                    :qid,
                    :description,
                    :product_id,
                    :product_code,
                    :product_name,
                    :quantity,
                    :unit,
                    :rate,
                    :rate_unit,
                    :duration,
                    :payment_terms,
                    :billing_terms,
                    :line_total,
                    :position,
                    :part_id,
                    :group_no,
                    :hsn_code,
                    :sac_code,
                    :remark,
                    :locations_title,
                    CAST(:locations AS jsonb),
                    CAST(:inclusions AS jsonb),
                    CAST(:origin AS jsonb),
                    :link_key,
                    :deposit_per_unit,
                    :duration_unit,
                    :note
                )
                """
            ),
            {
                "id": str(uuid4()),
                "qid": qid,
                **d,
                "product_name": d.get("description"),
                "line_total": line,
                "position": d.get("position") or n,
            },
        )


def list_quotations(db, enquiry_id=None, status=None, actor=None):
    clauses = []
    params = {}

    if enquiry_id:
        clauses.append("enquiry_id=:eid")
        params["eid"] = str(enquiry_id)

    if status:
        clauses.append("status=:status")
        params["status"] = status

    if actor and actor.get("role") == "Sales":
        clauses.append("EXISTS (SELECT 1 FROM sales_enquiries e WHERE e.enquiry_id=quotations.enquiry_id AND (e.created_by_user_id=:actor_id OR e.assigned_to_user_id=:actor_id))")
        params["actor_id"] = str(actor["user_id"])
    elif is_store(actor):
        clauses.append(store_quotation_clause())

    where = (
        " WHERE " + " AND ".join(clauses)
        if clauses
        else ""
    )

    ids = db.execute(
        text(
            "SELECT quotation_id FROM quotations"
            + where
            + " ORDER BY created_at DESC"
        ),
        params,
    ).mappings().all()

    return [
        _fetch(db, x["quotation_id"])
        for x in ids
    ]


def get_quotation(db, qid):
    data = _fetch(db, qid)

    if not data:
        raise HTTPException(
            status_code=404,
            detail="Quotation not found",
        )

    return data


# ---------------------------------------------------------------------------
# DD-014: parts
# ---------------------------------------------------------------------------

def _flat_spec(payload) -> dict:
    """The single part of a request sent without `parts` (the pre-Phase-5 form)."""
    return {
        "part_id": None, "category": payload.category, "title": None, "show_tax": None, "note": None,
        "duration_unit": None, "deposit_mode": None,
        "groups": [], "tax_percent": payload.tax_percent, "freight": payload.freight,
        # 6d: an unsent deposit means "computed" for a Rental part, not 0.
        "security_deposit": payload.security_deposit if "security_deposit" in payload.model_fields_set else None,
        "terms": payload.terms,
        "payment_terms": payload.payment_terms, "billing_terms": payload.billing_terms,
        "scope_clauses": payload.scope_clauses, "items": [i.model_dump() for i in payload.items],
    }


def _part_specs(parts) -> list[dict]:
    specs = []
    for part in parts:
        spec = part.model_dump()
        # Keep the clause models: normalize_clauses reads them with exclude_none.
        spec["scope_clauses"] = part.scope_clauses
        specs.append(spec)
    return specs


def _deposit_rates(db, product_ids) -> dict:
    """6d: the current deposit per unit of these products: the product's own value, else
    its category's."""
    ids = sorted({str(p) for p in product_ids if p})
    if not ids:
        return {}
    rows = db.execute(text("""SELECT CAST(p.product_id AS TEXT) AS product_id, p.deposit_per_unit,
            c.deposit_per_unit AS category_deposit_per_unit
        FROM products p LEFT JOIN product_categories c ON c.category_id = p.category_id
        WHERE CAST(p.product_id AS TEXT) = ANY(:ids)"""), {"ids": ids}).mappings()
    out = {}
    for r in rows:
        value = r.get("deposit_per_unit")
        out[str(r["product_id"])] = money(value if value is not None else r.get("category_deposit_per_unit"))
    return out


# DD-021: the deposit choice of a new Rental part ("auto" or "none"). Admin may change it.
RENTAL_DEPOSIT_DEFAULT_KEY = "quotation.rental_deposit_default"
DEFAULT_RENTAL_DEPOSIT = "auto"
DEPOSIT_MODES = ("auto", "none")


def rental_deposit_default(db) -> str:
    value = get_config_value(db, RENTAL_DEPOSIT_DEFAULT_KEY, DEFAULT_RENTAL_DEPOSIT)
    return value if value in DEPOSIT_MODES else DEFAULT_RENTAL_DEPOSIT


def form_defaults(db) -> dict:
    """DD-021: defaults the quotation form needs from Admin configuration."""
    return {"rental_deposit_default": rental_deposit_default(db)}


def _deposit_mode(db, category, spec, previous):
    """DD-021: "auto" / "none" for a Rental part: the sent choice, else the stored part's
    (NULL on parts saved before DD-021 = auto), else the Admin default. None otherwise."""
    if category != "Rental":
        return None
    if spec.get("deposit_mode") in DEPOSIT_MODES:
        return spec["deposit_mode"]
    if previous is not None and previous.get("category") == category:
        return previous.get("deposit_mode") or "auto"
    return rental_deposit_default(db)


def _part_deposit(db, category, spec, items, previous):
    """6d: the security deposit of a part -> (deposit, computed, overridden).

    Rental: every product line snapshots its deposit per unit (kept from the stored part
    for the same product, else read from the master), and the computed deposit is
    Σ quantity × deposit per unit. Sales may override it: the sent value is kept and the
    part shows "changed". An unset flag counts as an override only when a different
    value is sent. Outright Sale: no deposit. Other sale types keep the sent value."""
    if category != "Rental":
        for item in items:
            item["deposit_per_unit"] = None
        if quotation_parts.is_outright(category):
            return money(0), None, False
        return money(spec.get("security_deposit") or 0), None, False
    kept = {}
    for item in (previous or {}).get("items") or []:
        if item.get("product_id") and item.get("deposit_per_unit") is not None:
            kept.setdefault(str(item["product_id"]), money(item["deposit_per_unit"]))
    rates = _deposit_rates(db, [i.get("product_id") for i in items
                                if i.get("product_id") and str(i["product_id"]) not in kept])
    for item in items:
        product = str(item.get("product_id") or "")
        item["deposit_per_unit"] = kept.get(product, rates.get(product)) if product else None
    computed = quotation_parts.deposit_total(items)
    if spec.get("deposit_mode") == "none":
        # DD-021: no deposit at all: ₹0, not an override, so no "changed" tag.
        return money(0), computed, False
    sent = spec.get("security_deposit")
    overridden = spec.get("deposit_overridden")
    if overridden is None:
        overridden = sent is not None and money(sent) != computed
    return (money(sent or 0) if overridden else computed), computed, bool(overridden)


def _build_part(db, enquiry, spec, position, previous=None, multi=False, validity_days=None):
    """One part ready to store: terms snapshot (DD-011), scope (DD-013), totals and groups.

    `previous` is the stored part with the same part_id on a draft edit. While its sale
    type is unchanged, omitted terms / scope keep its snapshot. Otherwise they are built
    from the master and the defaults, as on create.

    6d: an Outright Sale part without a Payment choice gets "Advance", printed as its last
    term, and every validity clause takes the quotation's validity days."""
    category = spec["category"]
    items = [dict(i) for i in spec["items"]]
    _check_products(db, items)
    # DD-019: a Rental line without its own unit takes the part's default (None = month).
    # Other sale types keep what was sent: the unit only matters on Rental parts.
    duration_unit = spec.get("duration_unit")
    if duration_unit is None and previous is not None and previous.get("category") == category:
        duration_unit = previous.get("duration_unit")
    if category == "Rental":
        for item in items:
            item["duration_unit"] = item.get("duration_unit") or duration_unit
            if item["duration_unit"] and not (item.get("rate_unit") or "").strip():
                item["rate_unit"] = quotation_parts.rate_unit_for(item["duration_unit"])
    same = previous is not None and previous.get("category") == category
    payment_terms = terms_engine.default_payment(category, _clean_option(spec.get("payment_terms")))
    billing_terms = _clean_option(spec.get("billing_terms"))
    previous_lines = ((previous or {}).get("master_terms_snapshot") or {}).get("terms") or []
    if same and spec.get("terms") is None:
        terms = _clean_terms(previous.get("terms"))
        generated = previous_lines
    elif same:
        terms = _clean_terms(spec["terms"])
        generated = previous_lines
    else:
        generated = build_quotation_terms(db, category, payment_terms, billing_terms, validity_days)
        terms = _clean_terms(spec["terms"] if spec.get("terms") is not None else [t["text"] for t in generated])
    if terms_engine.payment_last(category):
        terms = terms_engine.outright_terms(terms, payment_terms)
    terms = terms_engine.apply_validity(terms, validity_days)
    generated = [{**g, "text": t} for g, t in
                 zip(generated, terms_engine.apply_validity([g.get("text") for g in generated], validity_days))]
    snapshot = snapshot_for(terms, category, payment_terms, billing_terms, generated)

    deposit_mode = _deposit_mode(db, category, spec, previous)
    deposit, deposit_computed, deposit_overridden = _part_deposit(
        db, category, {**spec, "deposit_mode": deposit_mode}, items, previous)
    if spec.get("scope_clauses") is not None:
        scope = scope_of_work.normalize_clauses(spec["scope_clauses"])
    elif same:
        scope = list(previous.get("scope_clauses") or [])
    else:
        scope = scope_of_work.build_scope(db, category, scope_of_work.customer_for(enquiry), items, deposit)
    if category == "Rental":
        scope = scope_of_work.without_unused_deposit_clause(scope, deposit)
    subtitle = (previous.get("scope_subtitle") if same else None) or scope_of_work.scope_subtitle(category)

    if spec.get("show_tax") is not None:
        show_tax = bool(spec["show_tax"])
    elif same:
        show_tax = bool(previous.get("show_tax", True))
    else:
        # DD-014 rule 9: only an Outright Sale part of a multi-part quotation hides its GST rows.
        show_tax = quotation_parts.default_show_tax(category) if multi else True

    return {
        # A stored part keeps its id. Any other id sent by a client is not trusted.
        "part_id": str(previous["part_id"]) if previous and previous.get("part_id") else str(uuid4()),
        "position": position,
        "letter": quotation_parts.letter(position),
        "category": category,
        "title": (spec.get("title") or "").strip() or None,
        "show_tax": show_tax,
        "note": (spec.get("note") or "").strip() or None,
        "duration_unit": duration_unit if category == "Rental" else None,
        "deposit_mode": deposit_mode,
        "groups": quotation_parts.normalize_groups(spec.get("groups"), items),
        "tax_percent": spec.get("tax_percent"),
        "freight": spec.get("freight") or 0,
        "security_deposit": deposit,
        "deposit_computed": deposit_computed,
        "deposit_overridden": deposit_overridden,
        **quotation_parts.part_totals(items, spec.get("freight"), spec.get("tax_percent"), deposit),
        "terms": terms,
        "payment_terms": payment_terms,
        "billing_terms": billing_terms,
        "master_terms_snapshot": snapshot,
        "scope_clauses": scope,
        "scope_subtitle": subtitle,
        "items": items,
    }


def _header_from_parts(parts) -> dict:
    """Header columns: Part A's sale type, tax rate, terms and scope (read by pre-Phase-5
    code) and the sums over all parts."""
    first = parts[0]
    return {
        "category": first["category"],
        "tax_percent": first["tax_percent"],
        "terms": first["terms"],
        "payment_terms": first["payment_terms"],
        "billing_terms": first["billing_terms"],
        "master_terms_snapshot": first["master_terms_snapshot"],
        "scope_clauses": first["scope_clauses"],
        "scope_subtitle": first["scope_subtitle"],
        **quotation_parts.header_totals(parts),
    }


_PART_COLUMNS = ("part_id", "position", "category", "title", "show_tax", "note", "tax_percent", "freight",
                 "security_deposit", "payment_terms", "billing_terms", "scope_subtitle",
                 "deposit_computed", "deposit_overridden", "duration_unit", "deposit_mode")


def _insert_parts(db, qid, parts):
    """Store the parts and their items. Item positions run across the whole quotation."""
    position = 0
    for part in parts:
        db.execute(text("""
            INSERT INTO quotation_parts (
                part_id, quotation_id, position, category, title, show_tax, note, groups,
                tax_percent, freight, security_deposit, subtotal, taxable_amount, tax_amount,
                total_basic_amount, total_amount, terms_json, payment_terms, billing_terms,
                master_terms_snapshot, scope_json, scope_subtitle, deposit_computed, deposit_overridden,
                duration_unit, deposit_mode, created_at)
            VALUES (
                :part_id, :qid, :position, :category, :title, :show_tax, :note, CAST(:groups AS jsonb),
                :tax_percent, :freight, :security_deposit, :subtotal, :taxable_amount, :tax_amount,
                :total_basic_amount, :total_amount, CAST(:terms AS jsonb), :payment_terms, :billing_terms,
                CAST(:snapshot AS jsonb), CAST(:scope AS jsonb), :scope_subtitle, :deposit_computed,
                COALESCE(:deposit_overridden, FALSE), :duration_unit, :deposit_mode, CURRENT_TIMESTAMP)
        """), {
            "qid": str(qid),
            **{k: part.get(k) for k in _PART_COLUMNS},
            **{k: money(part.get(k)) for k in quotation_parts.TOTAL_FIELDS},
            "groups": json.dumps(part.get("groups") or []),
            "terms": _json(part.get("terms")),
            "snapshot": json.dumps(part["master_terms_snapshot"]) if part.get("master_terms_snapshot") else None,
            "scope": _json(part.get("scope_clauses")),
        })
        items = []
        for item in quotation_parts.ordered_items(part["items"]):
            position += 1
            items.append({**item, "position": position})
        _insert_items(db, qid, items, part["part_id"])


# DD-014: notes offered under a part, by sale type. "{equipment}" is replaced in the form
# with the part's equipment (for example "Walkie-talkie & Base Station").
DEFAULT_PART_NOTE_PRESETS = {
    "Rental": [
        "Please note that the above offer is for Rental of Public Mobile Radio Trunking {equipment} only. "
        "We hereby request you to consider the another offer of Airtime, for Public Mobile Radio Trunking "
        "{equipment} from \u201cAirtalk Solutions and Services Private Limited\u201d.",
    ],
}
PART_NOTE_PRESETS_KEY = "quotation.part_note_presets"


def part_note_presets(db) -> dict:
    """{sale type: [note, …]} from Admin configuration, else the built-in defaults."""
    value = get_config_value(db, PART_NOTE_PRESETS_KEY, DEFAULT_PART_NOTE_PRESETS)
    if not isinstance(value, dict):
        return DEFAULT_PART_NOTE_PRESETS
    return {str(k): [str(n) for n in v if str(n).strip()] for k, v in value.items() if isinstance(v, list)}


def _parts_of(q) -> list[dict]:
    """The stored parts of a fetched quotation, or its header as one part."""
    if q.get("parts"):
        return q["parts"]
    part = quotation_parts.legacy_part(q, q.get("items") or [])
    part["part_id"] = str(q.get("quotation_id") or "") or None
    return [part]


def _copy_parts(db, new_qid, parts):
    """A revision copies every part with its snapshots as stored (new part ids)."""
    _insert_parts(db, new_qid, [{**part, "part_id": str(uuid4())} for part in parts])


def _sender(user) -> dict:
    """DD-014: the closing-block / email signature snapshot taken from a user."""
    return {
        "sender_name": user.get("full_name") or user.get("name") or None,
        "sender_mobile": user.get("mobile") or None,
        "sender_tel": user.get("tel") or None,
    }


def resolved_sender(db, q, enquiry=None) -> dict:
    """Phase 6a: the closing-block sender of a quotation.

    The snapshot (creator, then the user who last saved the draft) wins. Quotations
    without one fall back to the enquiry owner, then to the creator's name.
    """
    if q.get("sender_name"):
        return {"sender_name": q.get("sender_name"), "sender_mobile": q.get("sender_mobile") or None,
                "sender_tel": q.get("sender_tel") or None}
    enquiry = enquiry if enquiry is not None else _enquiry_row(db, q.get("enquiry_id"))
    owner_id = enquiry.get("assigned_to_user_id")
    if owner_id:
        owner = db.execute(text("SELECT name, mobile, tel FROM users WHERE user_id=:id"),
                           {"id": str(owner_id)}).mappings().first()
        if owner and owner.get("name"):
            return _sender(dict(owner))
    return {"sender_name": q.get("created_by_name") or None, "sender_mobile": None, "sender_tel": None}


# Phase 6a: the sender is the creator of the quotation (or of the revision). A draft save
# refreshes it from the saver's current profile only when the saver is that creator, so
# saves by a Sales Manager, Admin or approver never change the sender.
_REFRESH_SENDER = """
                sender_name=CASE WHEN CAST(created_by_user_id AS TEXT)=:saver_id
                    THEN COALESCE(:sender_name, sender_name) ELSE sender_name END,
                sender_mobile=CASE WHEN CAST(created_by_user_id AS TEXT)=:saver_id
                    THEN :sender_mobile ELSE sender_mobile END,
                sender_tel=CASE WHEN CAST(created_by_user_id AS TEXT)=:saver_id
                    THEN :sender_tel ELSE sender_tel END,"""


def _saver(user) -> dict:
    """Parameters of _REFRESH_SENDER for the user saving a draft."""
    return {"saver_id": str(user.get("user_id")), **_sender(user)}


def create_quotation(db, payload, user):
    enquiry = db.execute(
        text(
            "SELECT * FROM sales_enquiries "
            "WHERE enquiry_id=:id"
        ),
        {"id": str(payload.enquiry_id)},
    ).mappings().first()

    if not enquiry:
        raise HTTPException(
            status_code=404,
            detail="Enquiry not found",
        )

    if user.get("role") == "Sales" and str(user["user_id"]) not in (
        str(enquiry.get("created_by_user_id")), str(enquiry.get("assigned_to_user_id"))
    ):
        raise HTTPException(status_code=403, detail="Enquiry is not accessible to this sales employee")

    if enquiry["status"] in ("Lost", "Cancelled"):
        raise HTTPException(
            status_code=409,
            detail="Cannot quote against a closed enquiry",
        )

    qid = str(uuid4())

    qnum = (
        "QT-"
        + datetime.now().strftime("%Y%m")
        + "-"
        + uuid4().hex[:6].upper()
    )

    # DD-014: one part per entry of `parts`, or a single part from the flat fields.
    # Per part (in _build_part):
    # - DD-011: terms come from the master for its sale type plus the chosen Payment and
    #   Billing options, unless the user sent an edited list. Either way the final list is
    #   snapshotted, so later master changes never alter this quotation.
    # - DD-013: the Scope of Work defaults to the standard rental clauses (customer inserted,
    #   damage table filtered by the equipment quoted) unless the user sent their own list.
    #   Either way it is stored as a snapshot and never regenerated from the defaults.
    specs = _part_specs(payload.parts) if payload.parts is not None else [_flat_spec(payload)]
    parts = [_build_part(db, enquiry, spec, n, multi=len(specs) > 1, validity_days=payload.validity_days)
             for n, spec in enumerate(specs, 1)]
    _check_accessories(db, parts)
    head = _header_from_parts(parts)

    # DD-012: the letter body is generated from the attendees unless the user sent their own text.
    attendees = letter.check_attendees(db, payload.attendees)
    body_text = (payload.body_text or "").strip() or generate_body_text(
        db, enquiry, attendees, payload.requirement, payload.subject, user=user, multi_part=len(parts) > 1)

    db.execute(
        text(
            """
            INSERT INTO quotations (
                quotation_id,
                quotation_number,
                enquiry_id,
                customer_id,
                customer_name,
                company_name,
                contact_person,
                email,
                phone,
                billing_address,
                site_name,
                site_address,
                category,
                quotation_date,
                valid_until,
                subject,
                requirement,
                revision,
                revision_number,
                status,
                is_latest_revision,
                validity_days,
                tax_percent,
                tax_type,
                freight,
                security_deposit,
                discount,
                subtotal,
                total_basic_amount,
                taxable_amount,
                tax_amount,
                total,
                total_amount,
                terms_json,
                payment_terms,
                billing_terms,
                master_terms_snapshot,
                scope_json,
                scope_subtitle,
                attendees,
                body_text,
                sender_name,
                sender_mobile,
                sender_tel,
                created_by_user_id,
                created_by_name,
                created_at,
                updated_at
            )
            VALUES (
                :id,
                :number,
                :eid,
                :customer_id,
                :customer_name,
                :company_name,
                :contact_person,
                :email,
                :phone,
                :billing_address,
                :site_name,
                :site_address,
                :category,
                CURRENT_DATE,
                CURRENT_DATE + (:validity * INTERVAL '1 day'),
                :subject,
                :requirement,
                1,
                1,
                'Draft',
                TRUE,
                :validity,
                :tax_percent,
                :tax_type,
                :freight,
                :deposit,
                :discount,
                :subtotal,
                :basic,
                :taxable,
                :tax,
                :total,
                :total,
                :terms,
                :payment_terms,
                :billing_terms,
                CAST(:snapshot AS jsonb),
                CAST(:scope AS jsonb),
                :scope_subtitle,
                CAST(:attendees AS jsonb),
                :body_text,
                :sender_name,
                :sender_mobile,
                :sender_tel,
                :uid,
                :uname,
                CURRENT_TIMESTAMP,
                CURRENT_TIMESTAMP
            )
            """
        ),
        {
            "id": qid,
            "number": qnum,
            "eid": str(payload.enquiry_id),
            "customer_id": enquiry.get("customer_id"),
            "customer_name": (
                enquiry.get("customer_name")
                or enquiry.get("company_name")
                or enquiry.get("contact_person")
                or "Unknown Customer"
            ),
            "company_name": enquiry.get("company_name"),
            "contact_person": enquiry.get("contact_person"),
            "email": enquiry.get("email"),
            "phone": enquiry.get("phone"),
            "billing_address": enquiry.get("address"),
            "site_name": enquiry.get("site_name"),
            "site_address": enquiry.get("site_address"),
            "category": head["category"],
            "subject": payload.subject,
            "requirement": payload.requirement,
            "validity": payload.validity_days,
            "tax_percent": head["tax_percent"],
            "tax_type": payload.tax_type,
            "freight": head["freight"],
            "deposit": head["security_deposit"],
            "discount": 0,
            "subtotal": head["subtotal"],
            "basic": head["total_basic_amount"],
            "taxable": head["taxable_amount"],
            "tax": head["tax_amount"],
            "total": head["total_amount"],
            "terms": _json(head["terms"]),
            "payment_terms": head["payment_terms"],
            "billing_terms": head["billing_terms"],
            "snapshot": json.dumps(head["master_terms_snapshot"]),
            "scope": _json(head["scope_clauses"]),
            "scope_subtitle": head["scope_subtitle"],
            "attendees": json.dumps(attendees),
            "body_text": body_text,
            **_sender(user),
            "uid": user["user_id"],
            "uname": (
                user.get("full_name")
                or user.get("name")
                or ""
            ),
        },
    )

    _insert_parts(db, qid, parts)

    _history(
        db,
        qid,
        None,
        "Draft",
        user,
        "Quotation created",
    )

    sync_enquiry_status(db, payload.enquiry_id, "quotation_created", user, f"Quotation {qnum} created")

    db.commit()

    return get_quotation(db, qid)

# FIXED: column names now match the actual PostgreSQL schema
def _history(db, qid, old, new, user, notes=None, changes=None):
    db.execute(
        text(
            """
            INSERT INTO quotation_status_history (
                history_id,
                quotation_id,
                previous_status,
                new_status,
                changed_by_user_id,
                changed_by_name,
                note,
                changes,
                changed_at
            )
            VALUES (
                :id,
                :qid,
                :old,
                :new,
                :uid,
                :uname,
                :notes,
                CAST(:changes AS jsonb),
                CURRENT_TIMESTAMP
            )
            """
        ),
        {
            "id": str(uuid4()),
            "qid": qid,
            "old": old,
            "new": new,
            "uid": user["user_id"],
            "uname": (
                user.get("full_name")
                or user.get("name")
                or ""
            ),
            "notes": notes,
            "changes": json.dumps(changes, default=str) if changes else None,
        },
    )


# Draft edit (PATCH /quotations/{id}): QuotationDraftUpdate field -> (column, stored as JSONB).
# Must cover every field of QuotationDraftUpdate except items (tests check this).
_DRAFT_COLUMNS = {
    "subject": ("subject", False),
    "requirement": ("requirement", False),
    "validity_days": ("validity_days", False),
    "tax_percent": ("tax_percent", False),
    "tax_type": ("tax_type", False),
    "freight": ("freight", False),
    "security_deposit": ("security_deposit", False),
    "terms": ("terms_json", True),
    "payment_terms": ("payment_terms", False),
    "billing_terms": ("billing_terms", False),
    "scope_clauses": ("scope_json", True),
    "attendees": ("attendees", True),
    "body_text": ("body_text", False),
}

# F23: draft fields recorded in the history with old and new values (besides items and totals).
_TRACKED_FIELDS = ("subject", "requirement", "validity_days", "tax_percent", "tax_type", "freight",
                   "security_deposit", "payment_terms", "billing_terms", "terms", "scope_clauses",
                   "attendees", "body_text")
_TRACKED_TOTALS = (("subtotal", 0), ("taxable_amount", 1), ("tax_amount", 2), ("total_amount", 3))
_ITEM_KEYS = ("description", "product_id", "quantity", "unit", "rate", "rate_unit", "duration",
              "duration_unit", "group_no", "hsn_code", "sac_code", "remark", "note", "locations_title",
              "locations", "inclusions")
# DD-014: part values recorded by F23 (besides its items).
_PART_KEYS = ("category", "title", "show_tax", "note", "duration_unit", "deposit_mode", "groups", "tax_percent", "freight",
              "security_deposit", "payment_terms", "billing_terms", "terms", "scope_clauses")
# Request fields that change a part (the flat single-part form of PART_FIELDS).
_PART_LEVEL = ("tax_percent", "freight", "security_deposit", "terms", "payment_terms", "billing_terms",
               "scope_clauses")


def _clean_option(value):
    value = (value or "").strip()
    return value or None


def _clean_terms(terms):
    return [str(t).strip() for t in (terms or []) if t and str(t).strip()]


def _plain_value(value):
    """Comparable, JSON-friendly form: 10, 10.0 and Decimal('10.00') all become '10'."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (Decimal, int, float)):
        d = Decimal(str(value))
        return str(d.quantize(Decimal(1))) if d == d.to_integral_value() else str(d.normalize())
    if isinstance(value, list):
        return [_plain_value(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain_value(v) for k, v in value.items()}
    return value if isinstance(value, str) else str(value)


def _item_summary(items):
    return [{k: _plain_value(i.get(k) if i.get(k) is not None else _ITEM_DEFAULTS.get(k)) for k in _ITEM_KEYS}
            for i in items or []]


def _part_summary(part):
    out = {k: _plain_value(part.get(k)) for k in _PART_KEYS}
    out["show_tax"] = bool(part.get("show_tax", True))
    out["items"] = _item_summary(part.get("items"))
    return out


def _parts_changes(old_parts, new_parts):
    """F23 for parts (DD-014). A single-part quotation that stays single-part records the
    same field names as before Phase 5 ("terms", "items", …). Otherwise fields are named
    "part_B.terms", and an added / removed part is "part_C" with its sale type and title."""
    changes = []
    single = len(old_parts) == 1 and len(new_parts) == 1
    for n in range(max(len(old_parts), len(new_parts))):
        tag = f"part_{quotation_parts.letter(n + 1)}"
        before = _part_summary(old_parts[n]) if n < len(old_parts) else None
        after = _part_summary(new_parts[n]) if n < len(new_parts) else None
        if before is None or after is None:
            brief = lambda s: None if s is None else {"category": s["category"], "title": s["title"]}  # noqa: E731
            changes.append({"field": tag, "old": brief(before), "new": brief(after)})
            continue
        for key, value in after.items():
            if before[key] != value:
                changes.append({"field": key if single else f"{tag}.{key}", "old": before[key], "new": value})
    return changes


def _draft_changes(old, data, items, new_totals):
    """F23: [{field, old, new}] for every value a draft edit changes."""
    changes = []
    for field in _TRACKED_FIELDS:
        if field in data:
            before, after = _plain_value(old.get(field)), _plain_value(data[field])
            if before != after:
                changes.append({"field": field, "old": before, "new": after})
    if items is not None:
        before, after = _item_summary(old.get("items")), _item_summary(items)
        if before != after:
            changes.append({"field": "items", "old": before, "new": after})
    for field, index in _TRACKED_TOTALS:
        before, after = _plain_value(old.get(field)), _plain_value(new_totals[index])
        if before != after:
            changes.append({"field": field, "old": before, "new": after})
    return changes


_HEADER_ONLY = ("subject", "requirement", "validity_days", "tax_type", "attendees", "body_text")


def _update_draft_parts(db, qid, old, payload, user):
    """DD-014: a draft edit that sends `parts` replaces every part and its items. Parts
    sent with their stored part_id keep their terms / scope snapshot when those are
    omitted and the sale type is unchanged."""
    data = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if k != "parts"}
    unknown = sorted(k for k in data if k not in _HEADER_ONLY)
    if unknown:
        raise HTTPException(status_code=422, detail="Unsupported field: " + ", ".join(unknown))
    if "attendees" in data:
        data["attendees"] = letter.check_attendees(db, data["attendees"])
    if "body_text" in data:
        data["body_text"] = (data["body_text"] or "").strip() or None

    enquiry = _enquiry_row(db, old["enquiry_id"])
    specs = _part_specs(payload.parts)
    stored = {str(p["part_id"]): p for p in _parts_of(old) if p.get("part_id")}
    parts, used = [], set()
    for n, spec in enumerate(specs, 1):
        key = str(spec.get("part_id") or "")
        previous = stored.get(key) if key not in used else None
        used.add(key)
        parts.append(_build_part(db, enquiry, spec, n, previous, multi=len(specs) > 1,
                                 validity_days=data.get("validity_days", old.get("validity_days"))))
    _check_accessories(db, parts, _kept_products(_parts_of(old)))
    head = _header_from_parts(parts)

    changes = []
    for field in _HEADER_ONLY:
        if field in data:
            before, after = _plain_value(old.get(field)), _plain_value(data[field])
            if before != after:
                changes.append({"field": field, "old": before, "new": after})
    changes += _parts_changes(_parts_of(old), parts)
    for field, _ in _TRACKED_TOTALS:
        before, after = _plain_value(old.get(field)), _plain_value(head[field])
        if before != after:
            changes.append({"field": field, "old": before, "new": after})

    sets, params = [], {"id": qid}
    for key, value in data.items():
        column, is_json = _DRAFT_COLUMNS[key]
        sets.append(f"{column}=CAST(:v_{column} AS jsonb)" if is_json else f"{column}=:v_{column}")
        params[f"v_{column}"] = _json(value) if is_json else value
    if "validity_days" in data:
        sets.append("valid_until=CAST(quotation_date + (:v_validity_days * INTERVAL '1 day') AS date)")
    if sets:
        db.execute(text("UPDATE quotations SET " + ", ".join(sets) + ",updated_at=CURRENT_TIMESTAMP "
                        "WHERE quotation_id=:id"), params)

    db.execute(text("DELETE FROM quotation_items WHERE quotation_id=:id"), {"id": qid})
    db.execute(text("DELETE FROM quotation_parts WHERE quotation_id=:id"), {"id": qid})
    _insert_parts(db, qid, parts)

    db.execute(text("""
        UPDATE quotations SET
            category=:category, tax_percent=:tax_percent, freight=:freight,
            security_deposit=:security_deposit, terms_json=CAST(:terms AS jsonb),
            payment_terms=:payment_terms, billing_terms=:billing_terms,
            master_terms_snapshot=CAST(:snapshot AS jsonb), scope_json=CAST(:scope AS jsonb),
            scope_subtitle=:scope_subtitle, subtotal=:subtotal, total_basic_amount=:total_basic_amount,
            taxable_amount=:taxable_amount, tax_amount=:tax_amount, total_amount=:total_amount,"""
        + _REFRESH_SENDER + """
            updated_at=CURRENT_TIMESTAMP
        WHERE quotation_id=:id"""), {
        "id": qid,
        **_saver(user),
        **{k: head[k] for k in ("category", "tax_percent", "freight", "security_deposit", "payment_terms",
                                "billing_terms", "scope_subtitle", *quotation_parts.TOTAL_FIELDS)},
        "terms": _json(head["terms"]),
        "snapshot": json.dumps(head["master_terms_snapshot"]) if head.get("master_terms_snapshot") else None,
        "scope": _json(head["scope_clauses"]),
    })

    if changes:
        _history(db, qid, "Draft", "Draft", user,
                 "Draft edited: " + ", ".join(c["field"] for c in changes), changes)
    db.commit()
    return get_quotation(db, qid)


def update_draft(db, qid, payload, user):
    # The only in-place edit. DD-004 relies on it staying Draft-only: commercial
    # changes to a sent quotation must be made through a revision.
    old = get_quotation(db, qid)

    if old["status"] != "Draft":
        raise HTTPException(
            status_code=409,
            detail="Only Draft quotations can be edited",
        )
    if old.get("is_latest_revision") is False:
        raise HTTPException(
            status_code=409,
            detail="Only the latest revision can be edited",
        )

    if payload.parts is not None:
        return _update_draft_parts(db, qid, old, payload, user)

    data = payload.model_dump(exclude_unset=True)
    data.pop("parts", None)
    items = data.pop("items", None)
    part_changed = items is not None or any(key in data for key in _PART_LEVEL)
    if part_changed and len(_parts_of(old)) > 1:
        raise HTTPException(
            status_code=422,
            detail="This quotation has several parts: send them in `parts`",
        )
    if items is not None:
        # Items are replaced as a whole, so every item needs all its fields with their defaults
        # (exclude_unset above would drop, for example, an unsent product_code).
        items = [item.model_dump() for item in payload.items]
        _check_products(db, items)
        _check_accessories(db, [{"items": items}], _kept_products(_parts_of(old)))

    # Check every field before writing anything.
    unknown = sorted(k for k in data if k not in _DRAFT_COLUMNS)
    if unknown:
        raise HTTPException(
            status_code=422,
            detail="Unsupported field: " + ", ".join(unknown),
        )

    for key in ("payment_terms", "billing_terms"):
        if key in data:
            data[key] = _clean_option(data[key])
    if "terms" in data:
        data["terms"] = _clean_terms(data["terms"])
    if "attendees" in data:
        data["attendees"] = letter.check_attendees(db, data["attendees"])
    if "body_text" in data:
        data["body_text"] = (data["body_text"] or "").strip() or None
    if "scope_clauses" in data:
        data["scope_clauses"] = scope_of_work.normalize_clauses(payload.scope_clauses)
    if old.get("category") == "Rental" and ("scope_clauses" in data or "security_deposit" in data):
        # DD-013: no refund clause without a security deposit (same rule as create).
        deposit = data.get("security_deposit", old.get("security_deposit"))
        current = data.get("scope_clauses", old.get("scope_clauses") or [])
        kept = scope_of_work.without_unused_deposit_clause(current, deposit)
        if "scope_clauses" in data or kept != current:
            data["scope_clauses"] = kept

    # New totals from the merged draft (same rule as create). A header-only edit keeps the
    # stored totals: with several parts they are sums the header alone cannot recompute.
    merged = {**old, **data}
    if part_changed:
        new_totals = _totals(
            items if items is not None else old["items"],
            merged["freight"],
            merged["tax_percent"],
            merged["security_deposit"],
        )
    else:
        new_totals = tuple(money(old.get(k)) for k in ("subtotal", "taxable_amount", "tax_amount", "total_amount"))
    changes = _draft_changes(old, data, items, new_totals)

    sets = []
    params = {"id": qid}
    snapshot = old.get("master_terms_snapshot")
    if {"terms", "payment_terms", "billing_terms"} & data.keys():
        # DD-011: the snapshot always mirrors the saved terms. Line sources are kept
        # from the previous snapshot. The master is not read here.
        previous = (old.get("master_terms_snapshot") or {}).get("terms") or []
        snapshot = snapshot_for(_clean_terms(merged.get("terms")), old.get("category"),
                                merged.get("payment_terms"), merged.get("billing_terms"), previous)
        sets.append("master_terms_snapshot=CAST(:v_snapshot AS jsonb)")
        params["v_snapshot"] = json.dumps(snapshot)
    for key, value in data.items():
        column, is_json = _DRAFT_COLUMNS[key]
        if is_json:
            sets.append(f"{column}=CAST(:v_{column} AS jsonb)")
            params[f"v_{column}"] = _json(value)
        else:
            sets.append(f"{column}=:v_{column}")
            params[f"v_{column}"] = value
    if "validity_days" in data:
        # Same rule as create: valid until the quotation date plus the validity period.
        sets.append("valid_until=CAST(quotation_date + (:v_validity_days * INTERVAL '1 day') AS date)")

    if part_changed:
        # DD-014: the single part is rewritten from the merged draft (same values as the header).
        part = dict(_parts_of(old)[0])
        part_items = items if items is not None else part["items"]
        part.update({
            "tax_percent": merged["tax_percent"], "freight": merged["freight"],
            "security_deposit": merged["security_deposit"], "terms": _clean_terms(merged.get("terms")),
            "payment_terms": merged.get("payment_terms"), "billing_terms": merged.get("billing_terms"),
            "master_terms_snapshot": snapshot, "scope_clauses": merged.get("scope_clauses") or [],
            "groups": quotation_parts.normalize_groups(part.get("groups"), part_items), "items": part_items,
            **quotation_parts.part_totals(part_items, merged["freight"], merged["tax_percent"],
                                          merged["security_deposit"]),
        })
        db.execute(text("DELETE FROM quotation_items WHERE quotation_id=:id"), {"id": qid})
        db.execute(text("DELETE FROM quotation_parts WHERE quotation_id=:id"), {"id": qid})
        _insert_parts(db, qid, [part])

    if sets:
        db.execute(
            text(
                "UPDATE quotations SET "
                + ", ".join(sets)
                + ",updated_at=CURRENT_TIMESTAMP "
                + "WHERE quotation_id=:id"
            ),
            params,
        )

    subtotal, taxable, tax, total = new_totals

    db.execute(
        text(
            """
            UPDATE quotations
            SET
                subtotal=:s,
                total_basic_amount=:basic,
                taxable_amount=:b,
                tax_amount=:t,
                total_amount=:tot,"""
            + _REFRESH_SENDER
            + """
                updated_at=CURRENT_TIMESTAMP
            WHERE quotation_id=:id
            """
        ),
        {
            "id": qid,
            **_saver(user),
            "s": subtotal,
            "basic": money(
                taxable + money(merged["security_deposit"])
            ) if part_changed else money(old.get("total_basic_amount") or taxable + money(merged.get("security_deposit"))),
            "b": taxable,
            "t": tax,
            "tot": total,
        },
    )

    if changes:
        _history(db, qid, "Draft", "Draft", user,
                 "Draft edited: " + ", ".join(c["field"] for c in changes), changes)

    db.commit()

    return get_quotation(db, qid)


def assert_sendable(q):
    """The send rules shared by "Mark sent" and the Outlook draft (DD-004, DD-012)."""
    # A Draft must be submitted for approval first (Draft -> Pending Approval),
    # so sending directly from Draft would skip the approval rules.
    # Under Negotiation -> Sent needs no new approval (DD-004): only Draft quotations
    # can be edited, so nothing commercial has changed since approval. Any commercial
    # change goes through create_revision -> Draft -> Pending Approval.
    if q["status"] not in (
        "Pending Approval",
        "Under Negotiation",
    ):
        raise HTTPException(
            status_code=409,
            detail="Quotation cannot be marked sent from current status",
        )

    if q["status"] == "Pending Approval" and q.get("approval_status") not in ("Approved", "Not Required"):
        raise HTTPException(
            status_code=409,
            detail="A manager must approve the quotation before it can be sent",
        )


def confirm_sent(db, qid, payload, user, pdf_mode=None, attachments=None):
    """Record a send. DD-016 rule 8: the Outlook draft passes how the PDFs were attached
    (pdf_mode) and their names. Other channels store no mode."""
    q = get_quotation(db, qid)
    assert_sendable(q)

    sent = payload.sent_at or datetime.now(timezone.utc)

    # DD-007: the follow-up defaults to quotation_follow_up_days working days after sending, at the configured time.
    follow = payload.follow_up_at or follow_up_rules.suggest_in_working_days(
        db, follow_up_rules.quotation_follow_up_days(db), sent)

    db.execute(
        text(
            """
            UPDATE quotations
            SET
                status='Sent',
                recipient=:recipient,
                channel=:channel,
                sent_at=:sent,
                follow_up_at=:follow,
                send_notes=:notes,
                send_pdf_mode=:pdf_mode,
                updated_at=CURRENT_TIMESTAMP
            WHERE quotation_id=:id
            """
        ),
        {
            "id": qid,
            "recipient": payload.recipient,
            "channel": payload.channel,
            "sent": sent,
            "follow": follow,
            "notes": payload.notes,
            "pdf_mode": pdf_mode,
        },
    )

    sent_as = {"pdf_mode": pdf_mode, "attachments": list(attachments or [])} if pdf_mode else None
    _history(db, qid, q["status"], "Sent", user, _sent_note(payload), sent_as)

    # Update enquiry status only when its workflow permits it.
    sync_enquiry_status(db, q["enquiry_id"], "quotation_sent", user,
                        f"Quotation {q['quotation_number']} sent to {payload.recipient}")

    # DD-007: a sent quotation always has one scheduled follow-up. A re-send replaces the previous one.
    cancel_scheduled_follow_ups(db, user, f"Quotation {q['quotation_number']} re-sent", quotation_id=qid)
    schedule_follow_up(db, q["enquiry_id"], _follow_up_owner(db, q, user),
                       f"Quotation {q['quotation_number']} follow-up", follow, user, quotation_id=str(qid))

    db.commit()

    return get_quotation(db, qid)


OUTLOOK_DRAFT_KIND = "outlook_draft"


def record_outlook_draft(db, q, user, to, cc, follow_up_at, pdf_mode, attachments):
    """DD-017 (BUG-01): generating the Outlook .eml is not a send. Only a history row is
    written (status unchanged), holding what "Mark as sent" needs later. Status, sent_at,
    the enquiry and follow-ups are left alone."""
    assert_sendable(q)
    qid = str(q["quotation_id"])
    changes = {
        "kind": OUTLOOK_DRAFT_KIND, "to": list(to), "cc": list(cc),
        "follow_up_at": follow_up_at.isoformat() if follow_up_at else None,
        "pdf_mode": pdf_mode, "attachments": list(attachments),
    }
    note = "Outlook draft generated for " + ", ".join(to)
    if len(attachments) > 1:
        note += f", {len(attachments)} PDFs (one per part)"
    _history(db, qid, q["status"], q["status"], user, note[:2000], changes)
    db.commit()


def pending_outlook_draft(db, q):
    """DD-017: the latest Outlook draft generated since the quotation's last status change,
    as {at, to, cc, follow_up_at, pdf_mode, attachments}, or None."""
    if not q or q.get("status") not in ("Pending Approval", "Under Negotiation"):
        return None
    row = db.execute(text("""SELECT changes, changed_at, new_status FROM quotation_status_history
        WHERE quotation_id=:id AND (previous_status IS DISTINCT FROM new_status
            OR changes->>'kind'=:kind)
        ORDER BY changed_at DESC LIMIT 1"""),
        {"id": str(q["quotation_id"]), "kind": OUTLOOK_DRAFT_KIND}).mappings().first()
    if not row or row.get("new_status") != q["status"]:
        return None
    changes = _decode_json_value(row.get("changes"), None)
    if not isinstance(changes, dict) or changes.get("kind") != OUTLOOK_DRAFT_KIND:
        return None
    return {"at": row.get("changed_at"), "to": list(changes.get("to") or []),
            "cc": list(changes.get("cc") or []), "follow_up_at": changes.get("follow_up_at"),
            "pdf_mode": changes.get("pdf_mode"), "attachments": list(changes.get("attachments") or [])}


def confirm_email_sent(db, qid, payload, user):
    """DD-017: "Mark as sent" after the user sent the Outlook draft. Records the real send
    with the draft's recipients, PDF mode and attachments."""
    q = get_quotation(db, qid)
    assert_sendable(q)
    draft = pending_outlook_draft(db, q)
    if not draft:
        raise HTTPException(status_code=409, detail="Create the Outlook draft first, then mark it as sent")
    follow = payload.follow_up_at
    if follow is None and draft.get("follow_up_at"):
        follow = datetime.fromisoformat(draft["follow_up_at"])
    sent = SentConfirmation(recipient=("; ".join(draft["to"]) or "Email")[:320], channel="Email",
                            sent_at=payload.sent_at, follow_up_at=follow, notes=payload.notes)
    return confirm_sent(db, qid, sent, user, pdf_mode=draft.get("pdf_mode") or "combined",
                        attachments=draft["attachments"])


def change_status(db, qid, payload, user):
    q = get_quotation(db, qid)

    new = payload.status
    old = q["status"]

    allowed = {
        "Draft": [
            "Pending Approval",
            "Cancelled",
        ],
        "Pending Approval": [
            "Draft",
            "Sent",
            "Cancelled",
        ],
        "Sent": [
            "Under Negotiation",
            "Won",
            "Lost",
            "Expired",
            "Cancelled",
        ],
        "Under Negotiation": [
            "Sent",  # DD-004: allowed because non-Draft quotations cannot be edited
            "Won",
            "Lost",
            "Cancelled",
        ],
        "Won": [],
        "Lost": [],
        "Expired": [],
        "Superseded": [],
        "Cancelled": [],
    }

    if new not in allowed.get(old, []):
        raise HTTPException(
            status_code=409,
            detail=f"Invalid quotation transition {old} -> {new}",
        )

    if old == "Pending Approval" and new == "Sent" and q.get("approval_status") not in ("Approved", "Not Required"):
        raise HTTPException(status_code=409, detail="A manager must approve the quotation before it can be sent")

    if new == "Pending Approval":
        # DD-015 (6c): a blank rate is never auto-filled, so it must be typed before approval.
        blank = quotation_parts.blank_rate_lines(_parts_of(q))
        if blank:
            raise HTTPException(status_code=422, detail="Rate is blank on " + ", ".join(blank)
                                + ". Enter a rate on every line before submitting for approval.")

    db.execute(
        text(
            """
            UPDATE quotations
            SET status=:s,
                updated_at=CURRENT_TIMESTAMP
            WHERE quotation_id=:id
            """
        ),
        {
            "id": qid,
            "s": new,
        },
    )

    if new == "Pending Approval":
        history = q.get("approval_history") or []
        if isinstance(history, str):
            history = json.loads(history)
        matched_rule = _approval_rule_for(db, q)
        requires_approval = matched_rule["requires_approval"] if matched_rule else True
        approval_status = "Pending" if requires_approval else "Not Required"
        history.append({"decision": "Submitted", "approval_status": approval_status,
                        "rule_id": str(matched_rule["rule_id"]) if matched_rule else None,
                        "actor_id": str(user["user_id"]), "at": datetime.now(timezone.utc).isoformat()})
        db.execute(text("UPDATE quotations SET approval_status=:approval_status,approval_history=CAST(:history AS JSONB) WHERE quotation_id=:id"),
                   {"id": qid, "approval_status": approval_status, "history": json.dumps(history)})
        if requires_approval:
            # DD-008: the submitter cannot approve, so notify every other active approver.
            from app.modules.notifications.service import notify
            approvers = db.execute(text("""SELECT user_id FROM users
                WHERE role IN ('Sales Manager','Admin') AND lower(status)='active' AND user_id<>:submitter"""),
                {"submitter": str(user["user_id"])}).scalars()
            for approver_id in approvers:
                notify(db, approver_id, "quotation_approval", "Quotation approval requested",
                       f"Quotation {q['quotation_number']} is waiting for approval.", "quotation", qid)

    _history(
        db,
        qid,
        old,
        new,
        user,
        payload.notes,
    )

    if new == "Won":
        sync_enquiry_status(db, q["enquiry_id"], "quotation_won", user,
                            f"Quotation {q['quotation_number']} won")
    if new in ("Won", "Lost", "Expired", "Cancelled"):
        cancel_scheduled_follow_ups(db, user, f"Quotation {q['quotation_number']} {new.lower()}", quotation_id=qid)

    db.commit()

    return get_quotation(db, qid)


def decide_approval(db, qid, payload, user):
    q = get_quotation(db, qid)
    if q["status"] != "Pending Approval":
        raise HTTPException(status_code=409, detail="Only quotations pending approval can receive an approval decision")
    if q.get("approval_status") != "Pending":
        raise HTTPException(status_code=409, detail="Quotation is not awaiting an approval decision")
    history = q.get("approval_history") or []
    if isinstance(history, str):
        history = json.loads(history)
    submitted = _last_submission(history)
    if submitted and str(submitted.get("actor_id")) == str(user["user_id"]):
        raise HTTPException(status_code=403, detail=(
            "You submitted this quotation, so another Sales Manager or Admin must approve it"))
    history.append({
        "decision": payload.decision,
        "comments": payload.comments,
        "actor_id": str(user["user_id"]),
        "actor_name": user.get("name"),
        "at": datetime.now(timezone.utc).isoformat(),
    })
    new_status = "Draft" if payload.decision == "Rejected" else "Pending Approval"
    db.execute(text("""UPDATE quotations SET approval_status=:approval,approval_history=CAST(:history AS JSONB),
        status=:status,updated_at=CURRENT_TIMESTAMP WHERE quotation_id=:id"""), {
        "approval": payload.decision, "history": json.dumps(history), "status": new_status, "id": qid,
    })
    if new_status != q["status"]:
        _history(db, qid, q["status"], new_status, user, payload.comments)
    from app.modules.notifications.service import notify
    sales_owner = db.execute(text("SELECT assigned_to_user_id FROM sales_enquiries WHERE enquiry_id=:id"),
                             {"id": str(q["enquiry_id"])}).scalar_one_or_none()
    recipient = sales_owner or q.get("created_by_user_id")
    if recipient:
        notify(db, recipient, "quotation_approval", f"Quotation {payload.decision.lower()}",
               payload.comments or f"Quotation {q['quotation_number']} was {payload.decision.lower()}.", "quotation", qid)
    db.commit()
    return get_quotation(db, qid)


def create_revision(db, qid, user, revision_reason=None, *, commit=True, allow_won=False, superseded_note=None):
    q = get_quotation(db, qid)

    allowed_statuses = {"Sent", "Under Negotiation"}
    if allow_won:
        allowed_statuses.add("Won")
    if q["status"] not in allowed_statuses:
        raise HTTPException(
            status_code=409,
            detail="Revision can only be created from a sent/negotiation quotation",
        )

    new_id = str(uuid4())

    # Original quotation is the base (no revision suffix).
    # First revision = R1, second = R2, etc.
    rev = q.get("revision_number") or q.get("revision") or 0

    # When revising an original quotation (revision 0/1 depending on legacy data),
    # first revision must be R1. When revising an existing revision, increment it.
    if not q.get("parent_quotation_id"):
        rev = 1
    else:
        rev = rev + 1

    # Always extract the base quotation number to prevent suffix stacking.
    base_num = q["quotation_number"].split("-R")[0]
    new_num = f"{base_num}-R{rev}"

    db.execute(
        text(
            """
            INSERT INTO quotations (
                quotation_id,
                quotation_number,
                enquiry_id,
                customer_id,
                customer_name,
                company_name,
                contact_person,
                email,
                phone,
                billing_address,
                site_name,
                site_address,
                category,
                quotation_date,
                valid_until,
                subject,
                requirement,
                revision,
                revision_number,
                parent_quotation_id,
                revision_reason,
                status,
                is_latest_revision,
                validity_days,
                tax_percent,
                tax_type,
                freight,
                security_deposit,
                discount,
                subtotal,
                total_basic_amount,
                taxable_amount,
                tax_amount,
                total,
                total_amount,
                terms_json,
                payment_terms,
                billing_terms,
                master_terms_snapshot,
                scope_json,
                scope_subtitle,
                attendees,
                body_text,
                sender_name,
                sender_mobile,
                sender_tel,
                created_by_user_id,
                created_by_name,
                created_at,
                updated_at
            )
            VALUES (
                :id,
                :number,
                :eid,
                :customer_id,
                :customer_name,
                :company_name,
                :contact_person,
                :email,
                :phone,
                :billing_address,
                :site_name,
                :site_address,
                :category,
                CURRENT_DATE,
                CURRENT_DATE + (:validity * INTERVAL '1 day'),
                :subject,
                :requirement,
                :rev,
                :rev,
                :id_parent,
                :revision_reason,
                'Draft',
                TRUE,
                :validity,
                :tax_percent,
                :tax_type,
                :freight,
                :deposit,
                :discount,
                :subtotal,
                :basic,
                :taxable,
                :tax,
                :total,
                :total,
                :terms,
                :payment_terms,
                :billing_terms,
                CAST(:snapshot AS jsonb),
                CAST(:scope AS jsonb),
                :scope_subtitle,
                CAST(:attendees AS jsonb),
                :body_text,
                :sender_name,
                :sender_mobile,
                :sender_tel,
                :uid,
                :uname,
                CURRENT_TIMESTAMP,
                CURRENT_TIMESTAMP
            )
            """
        ),
        {
            "id": new_id,
            "number": new_num,
            "eid": str(q["enquiry_id"]),
            "customer_id": q.get("customer_id"),
            "customer_name": (
                q.get("customer_name")
                or q.get("company_name")
                or q.get("contact_person")
                or "Unknown Customer"
            ),
            "company_name": q.get("company_name"),
            "contact_person": q.get("contact_person"),
            "email": q.get("email"),
            "phone": q.get("phone"),
            "billing_address": q.get("billing_address"),
            "site_name": q.get("site_name"),
            "site_address": q.get("site_address"),
            "category": q["category"],
            "subject": q["subject"],
            "requirement": q["requirement"],
            "rev": rev,
            "id_parent": str(qid),
            "revision_reason": revision_reason,
            "validity": q["validity_days"],
            "tax_percent": q["tax_percent"],
            "tax_type": q["tax_type"],
            "freight": q["freight"],
            "deposit": q["security_deposit"],
            "discount": q.get("discount") or 0,
            "subtotal": q["subtotal"],
            "basic": (
                q.get("total_basic_amount")
                or (
                    q["taxable_amount"]
                    + q["security_deposit"]
                )
            ),
            "taxable": q["taxable_amount"],
            "tax": q["tax_amount"],
            "total": q["total_amount"],
            # DD-011: the revision keeps the parent's terms snapshot as stored. The master
            # is not consulted, so later master edits never reach existing quotations.
            "terms": _json(q["terms"]),
            "payment_terms": q.get("payment_terms"),
            "billing_terms": q.get("billing_terms"),
            "snapshot": json.dumps(q["master_terms_snapshot"]) if q.get("master_terms_snapshot") else None,
            # DD-013: the scope snapshot (clauses, damage table, subtitle) is copied as stored.
            "scope": _json(q["scope_clauses"]),
            "scope_subtitle": q.get("scope_subtitle"),
            # DD-012: the letter body and attendees are copied as stored.
            "attendees": json.dumps(q.get("attendees") or []),
            "body_text": q.get("body_text"),
            # DD-014: the revision is signed by the user who creates it.
            **_sender(user),
            "uid": user["user_id"],
            "uname": (
                user.get("full_name")
                or user.get("name")
                or ""
            ),
        },
    )

    # DD-014: every part is copied with its terms / scope snapshot and items as stored.
    _copy_parts(db, new_id, _parts_of(q))

    _history(
        db,
        new_id,
        None,
        "Draft",
        user,
        "Revision created from " + q["quotation_number"],
    )

    db.execute(
        text(
            """
            UPDATE quotations
            SET status='Superseded',
                is_latest_revision=FALSE,
                updated_at=CURRENT_TIMESTAMP
            WHERE quotation_id=:id
            """
        ),
        {"id": qid},
    )

    _history(
        db,
        qid,
        q["status"],
        "Superseded",
        user,
        "Superseded by " + new_num + (f". {superseded_note}" if superseded_note else ""),
    )

    if commit:
        db.commit()

    return get_quotation(db, new_id)
def history(db, qid):
    get_quotation(db, qid)

    rows = [
        dict(x)
        for x in db.execute(
            text(
                """
                SELECT *
                FROM quotation_status_history
                WHERE quotation_id=:id
                ORDER BY changed_at
                """
            ),
            {"id": qid},
        ).mappings()
    ]
    return add_names(db, rows, ("changed_by_user_id",)) if rows else rows


def _enquiry_row(db, enquiry_id):
    row = db.execute(text("SELECT * FROM sales_enquiries WHERE enquiry_id=:id"),
                     {"id": str(enquiry_id)}).mappings().first()
    return dict(row) if row else {}


def generate_body_text(db, enquiry, attendees, requirement, subject=None, user=None, multi_part=False):
    """DD-012: the letter body for this enquiry contact, attendees and requirement.
    6d: with no (non-Admin) attendee, the default attendee is the quotation sender."""
    names = letter.attendee_names(db, attendees)
    if not names:
        default = letter.default_attendee(db, user, enquiry)
        names = letter.attendee_names(db, [default]) if default else []
    return letter.build_body_text((enquiry or {}).get("contact_person"), names,
                                  (requirement or "").strip() or subject, multi_part=multi_part)


def body_preview(db, payload, user):
    """POST /quotations/body-preview: the generated body, with the same access rule as create."""
    enquiry = _enquiry_row(db, payload.enquiry_id)
    if not enquiry:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    if user.get("role") == "Sales" and str(user["user_id"]) not in (
        str(enquiry.get("created_by_user_id")), str(enquiry.get("assigned_to_user_id"))
    ):
        raise HTTPException(status_code=404, detail="Enquiry not found")
    attendees = letter.check_attendees(db, payload.attendees)
    return {
        "body_text": generate_body_text(db, enquiry, attendees, payload.requirement, payload.subject,
                                        user=user, multi_part=payload.part_count > 1),
        # 6d: the form pre-selects the sender as attendee on a new quotation.
        "default_attendee_id": letter.default_attendee(db, user, enquiry),
    }


def scope_preview(db, payload, user):
    """POST /quotations/scope-preview (DD-013): the default Scope of Work for the quotation
    form. Same enquiry access rule as create. Nothing is saved."""
    enquiry = _enquiry_row(db, payload.enquiry_id)
    if not enquiry:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    if user.get("role") == "Sales" and str(user["user_id"]) not in (
        str(enquiry.get("created_by_user_id")), str(enquiry.get("assigned_to_user_id"))
    ):
        raise HTTPException(status_code=404, detail="Enquiry not found")
    items = [i.model_dump() for i in payload.items]
    clauses = scope_of_work.build_scope(db, payload.category, scope_of_work.customer_for(enquiry),
                                        items, payload.security_deposit)
    return {"subtitle": scope_of_work.scope_subtitle(payload.category), "clauses": clauses}


def attendee_options(db):
    """Active users as {user_id, name}, for the attendee picker (no emails or roles).
    6d: Admin users are never offered as attendees."""
    rows = db.execute(text("SELECT CAST(user_id AS TEXT) AS user_id, name FROM users "
                           "WHERE LOWER(status)='active' AND role <> 'Admin' ORDER BY name")).mappings()
    return [dict(r) for r in rows]


def email_draft_defaults(db, q, user):
    """DD-012: pre-filled Send quotation form: To = enquiry email, Subject, editable body."""
    enquiry = _enquiry_row(db, q["enquiry_id"])
    email = (enquiry.get("email") or q.get("email") or "").strip()
    contact = enquiry.get("contact_person") or q.get("contact_person")
    # DD-014: the same signature as the PDF closing block (the quotation's sender snapshot).
    # Phase 6a: quotations without a snapshot fall back to the enquiry owner, then the sending user.
    resolved = resolved_sender(db, q, enquiry)
    if not resolved["sender_name"]:
        resolved = _sender(user)
    sender = (resolved["sender_name"], resolved["sender_mobile"], resolved["sender_tel"])
    body = letter.default_email_body(contact, letter.attendee_names(db, q.get("attendees")),
                                     (q.get("requirement") or "").strip() or q.get("subject"), *sender)
    number = q.get("quotation_number")
    parts = q.get("parts") or []
    per_part = [letter.part_attachment_name(number, p.get("letter") or quotation_parts.letter(n), p.get("category"))
                for n, p in enumerate(parts, 1)] if len(parts) > 1 else [letter.attachment_name(number)]
    return {"to": [email] if email else [], "cc": [], "subject": q.get("subject") or "",
            "body": body, "attachment_name": letter.attachment_name(number),
            # DD-016 rule 8: the attachments of each send option (one PDF, or one per part).
            "part_count": len(parts),
            "attachment_names": {"combined": [letter.attachment_name(number)], "per_part": per_part}}


def _sent_note(payload):
    """F9: the history note shows how and to whom the quotation was sent, and the sender's notes."""
    note = f"Sent via {payload.channel} to {payload.recipient}"
    if payload.notes and payload.notes.strip():
        note += f" — {payload.notes.strip()}"
    return note


def _follow_up_owner(db, q, user):
    owner = db.execute(text("SELECT assigned_to_user_id FROM sales_enquiries WHERE enquiry_id=:id"),
                       {"id": str(q["enquiry_id"])}).scalar_one_or_none()
    return owner or user["user_id"]


def _set_status(db, q, new, user, note):
    db.execute(text("""UPDATE quotations SET status=:s,updated_at=CURRENT_TIMESTAMP WHERE quotation_id=:id"""),
               {"id": str(q["quotation_id"]), "s": new})
    _history(db, str(q["quotation_id"]), q["status"], new, user, note)


def _other_open_quotations(db, q):
    return list(db.execute(text("""SELECT quotation_number FROM quotations
        WHERE enquiry_id=:eid AND quotation_id<>:qid AND status IN ('Draft','Pending Approval','Sent','Under Negotiation')
        ORDER BY quotation_number"""), {"eid": str(q["enquiry_id"]), "qid": str(q["quotation_id"])}).scalars())


def _join_note(*parts):
    return ". ".join(part.strip().rstrip(".") for part in parts if part and part.strip()) or None


def customer_response(db, qid, payload, user):
    """Record the customer's response to a sent quotation (DD-009). One transaction."""
    q = get_quotation(db, qid)
    number = q["quotation_number"]
    outcome = payload.outcome
    allowed_from = {"Won": ("Sent", "Under Negotiation"), "Negotiation": ("Sent",),
                    "Revision Requested": ("Sent", "Under Negotiation"), "Lost": ("Sent", "Under Negotiation")}
    if q["status"] not in allowed_from[outcome]:
        raise HTTPException(409, f"Customer response '{outcome}' cannot be recorded while the quotation is {q['status']}")

    result = {"outcome": outcome, "revision": None, "enquiry_marked_lost": False, "follow_up_activity_id": None}
    notes = payload.notes.strip() if payload.notes else None

    if outcome == "Won":
        _set_status(db, q, "Won", user, _join_note("Customer accepted", notes))
        sync_enquiry_status(db, q["enquiry_id"], "quotation_won", user, f"Quotation {number} won")
        cancel_scheduled_follow_ups(db, user, f"Quotation {number} won", quotation_id=qid)

    elif outcome == "Negotiation":
        _set_status(db, q, "Under Negotiation", user, _join_note("Customer is negotiating", notes))
        cancel_scheduled_follow_ups(db, user, f"Quotation {number} under negotiation", quotation_id=qid)
        when = payload.follow_up_at or follow_up_rules.suggest_in_working_days(
            db, follow_up_rules.DEFAULT_NEGOTIATION_FOLLOW_UP_DAYS)
        activity = schedule_follow_up(db, q["enquiry_id"], _follow_up_owner(db, q, user),
                                      f"Negotiation follow-up: {number}", when, user, quotation_id=str(qid))
        result["follow_up_activity_id"] = str(activity["activity_id"])

    elif outcome == "Revision Requested":
        request = payload.revision_details.strip()
        cancel_scheduled_follow_ups(db, user, f"Customer requested a revision of {number}", quotation_id=qid)
        revision = create_revision(db, qid, user, f"Customer requested: {request}", commit=False,
                                   superseded_note=_join_note(f"Customer requested a revision: {request}", notes))
        when = payload.follow_up_at or follow_up_rules.suggest_in_working_days(db, 1)
        activity = schedule_follow_up(db, q["enquiry_id"], _follow_up_owner(db, q, user),
                                      f"Prepare revision {revision['quotation_number']}", when, user,
                                      quotation_id=str(revision["quotation_id"]), notes=request)
        result["revision"] = revision
        result["follow_up_activity_id"] = str(activity["activity_id"])

    else:  # Lost
        reason = f"{payload.lost_reason}: {payload.lost_reason_details.strip()}"
        others = _other_open_quotations(db, q)
        kept_open = f"Enquiry kept open: {', '.join(others)} still open" if others else None
        _set_status(db, q, "Lost", user, _join_note(f"Customer rejected – {reason}", notes, kept_open))
        cancel_scheduled_follow_ups(db, user, f"Quotation {number} lost", quotation_id=qid)
        if not others:
            _, error = mark_enquiry_lost(db, str(q["enquiry_id"]), payload.lost_reason,
                                         payload.lost_reason_details,
                                         notes or f"Quotation {number} lost: {payload.lost_reason_details.strip()}",
                                         user, commit=False)
            if error and "already closed" not in error:
                raise HTTPException(409, error)
            result["enquiry_marked_lost"] = error is None

    db.commit()
    result["quotation"] = get_quotation(db, qid)
    return result
