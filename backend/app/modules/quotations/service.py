from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4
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
from app.modules.enquiries.service import mark_enquiry_lost, sync_enquiry_status
from app.modules.quotation_terms.engine import build_quotation_terms, snapshot_for
from app.modules.quotations import letter
from app.modules.quotations import scope as scope_of_work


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
        if categories and quote.get("category") not in categories:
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

    h["items"] = [
        dict(x)
        for x in db.execute(
            text(
                "SELECT * FROM quotation_items "
                "WHERE quotation_id=:id ORDER BY position,item_id"
            ),
            {"id": qid},
        ).mappings()
    ]

    h["terms"] = _decode_json_value(h.get("terms_json"), [])
    h["master_terms_snapshot"] = _decode_json_value(h.get("master_terms_snapshot"), {}) or None
    # DD-013: older quotations stored plain strings, newer ones {text, damage_table?, table_note?}.
    h["scope_clauses"] = scope_of_work.normalize_clauses(_decode_json_value(h.get("scope_json"), []))
    h["attendees"] = [str(a) for a in (_decode_json_value(h.get("attendees"), []) or [])]

    return h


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
                * Decimal(str(i["rate"]))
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


def _insert_items(db, qid, items):
    for n, item in enumerate(items, 1):
        d = dict(item.model_dump() if hasattr(item, "model_dump") else item)
        # product_id links the line to the product master. Revision copies pass the
        # stored rows through, so the link is kept.
        d["product_id"] = str(d["product_id"]) if d.get("product_id") else None

        line = money(
            Decimal(str(d["quantity"]))
            * Decimal(str(d["rate"]))
            * Decimal(str(d.get("duration") or 1))
        )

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
                    position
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
                    :position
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


def _sender(user) -> dict:
    """DD-014: the closing-block / email signature snapshot taken from a user."""
    return {
        "sender_name": user.get("full_name") or user.get("name") or None,
        "sender_mobile": user.get("mobile") or None,
        "sender_tel": user.get("tel") or None,
    }


# DD-014: a draft save refreshes the signature from the creator's current profile.
_REFRESH_SENDER = """
                sender_name=COALESCE((SELECT u.name FROM users u
                    WHERE u.user_id=quotations.created_by_user_id), sender_name),
                sender_mobile=CASE WHEN EXISTS (SELECT 1 FROM users u
                    WHERE u.user_id=quotations.created_by_user_id)
                    THEN (SELECT u.mobile FROM users u WHERE u.user_id=quotations.created_by_user_id)
                    ELSE sender_mobile END,
                sender_tel=CASE WHEN EXISTS (SELECT 1 FROM users u
                    WHERE u.user_id=quotations.created_by_user_id)
                    THEN (SELECT u.tel FROM users u WHERE u.user_id=quotations.created_by_user_id)
                    ELSE sender_tel END,"""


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

    items = [
        i.model_dump()
        for i in payload.items
    ]
    _check_products(db, items)

    subtotal, taxable, tax, total = _totals(
        items,
        payload.freight,
        payload.tax_percent,
        payload.security_deposit,
    )

    # DD-011: terms come from the master for this sale type plus the chosen Payment and
    # Billing options, unless the user sent an edited list. Either way the final list is
    # snapshotted, so later master changes never alter this quotation.
    payment_terms = _clean_option(payload.payment_terms)
    billing_terms = _clean_option(payload.billing_terms)
    generated = build_quotation_terms(db, payload.category, payment_terms, billing_terms)
    terms = _clean_terms(payload.terms if payload.terms is not None else [t["text"] for t in generated])
    snapshot = snapshot_for(terms, payload.category, payment_terms, billing_terms, generated)

    # DD-013: the Scope of Work defaults to the standard rental clauses (customer inserted,
    # damage table filtered by the equipment quoted) unless the user sent their own list.
    # Either way it is stored as a snapshot and never regenerated from the defaults.
    if payload.scope_clauses is None:
        scope_clauses = scope_of_work.build_scope(db, payload.category, scope_of_work.customer_for(enquiry),
                                                  items, payload.security_deposit)
    else:
        scope_clauses = scope_of_work.normalize_clauses(payload.scope_clauses)
        if payload.category == "Rental":
            scope_clauses = scope_of_work.without_unused_deposit_clause(scope_clauses, payload.security_deposit)

    # DD-012: the letter body is generated from the attendees unless the user sent their own text.
    attendees = letter.check_attendees(db, payload.attendees)
    body_text = (payload.body_text or "").strip() or generate_body_text(
        db, enquiry, attendees, payload.requirement, payload.subject)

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
            "category": payload.category,
            "subject": payload.subject,
            "requirement": payload.requirement,
            "validity": payload.validity_days,
            "tax_percent": payload.tax_percent,
            "tax_type": payload.tax_type,
            "freight": payload.freight,
            "deposit": payload.security_deposit,
            "discount": 0,
            "subtotal": subtotal,
            "basic": money(
                taxable + money(payload.security_deposit)
            ),
            "taxable": taxable,
            "tax": tax,
            "total": total,
            "terms": _json(terms),
            "payment_terms": payment_terms,
            "billing_terms": billing_terms,
            "snapshot": json.dumps(snapshot),
            "scope": _json(scope_clauses),
            "scope_subtitle": scope_of_work.scope_subtitle(payload.category),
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

    _insert_items(db, qid, items)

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
_ITEM_KEYS = ("description", "product_id", "quantity", "unit", "rate", "rate_unit", "duration")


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
    return [{k: _plain_value(i.get(k)) for k in _ITEM_KEYS} for i in items or []]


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

    data = payload.model_dump(exclude_unset=True)
    items = data.pop("items", None)
    if items is not None:
        # Items are replaced as a whole, so every item needs all its fields with their defaults
        # (exclude_unset above would drop, for example, an unsent product_code).
        items = [item.model_dump() for item in payload.items]
        _check_products(db, items)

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

    # New totals from the merged draft (same rule as create).
    merged = {**old, **data}
    new_totals = _totals(
        items if items is not None else old["items"],
        merged["freight"],
        merged["tax_percent"],
        merged["security_deposit"],
    )
    changes = _draft_changes(old, data, items, new_totals)

    sets = []
    params = {"id": qid}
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

    if items is not None:
        db.execute(
            text(
                "DELETE FROM quotation_items "
                "WHERE quotation_id=:id"
            ),
            {"id": qid},
        )

        _insert_items(db, qid, items)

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
            "s": subtotal,
            "basic": money(
                taxable + money(merged["security_deposit"])
            ),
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


def confirm_sent(db, qid, payload, user):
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
        },
    )

    _history(db, qid, q["status"], "Sent", user, _sent_note(payload))

    # Update enquiry status only when its workflow permits it.
    sync_enquiry_status(db, q["enquiry_id"], "quotation_sent", user,
                        f"Quotation {q['quotation_number']} sent to {payload.recipient}")

    # DD-007: a sent quotation always has one scheduled follow-up. A re-send replaces the previous one.
    cancel_scheduled_follow_ups(db, user, f"Quotation {q['quotation_number']} re-sent", quotation_id=qid)
    schedule_follow_up(db, q["enquiry_id"], _follow_up_owner(db, q, user),
                       f"Quotation {q['quotation_number']} follow-up", follow, user, quotation_id=str(qid))

    db.commit()

    return get_quotation(db, qid)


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

    _insert_items(db, new_id, q["items"])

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


def generate_body_text(db, enquiry, attendees, requirement, subject=None):
    """DD-012: the letter body for this enquiry contact, attendees and requirement."""
    return letter.build_body_text((enquiry or {}).get("contact_person"),
                                  letter.attendee_names(db, attendees),
                                  (requirement or "").strip() or subject)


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
    return {"body_text": generate_body_text(db, enquiry, attendees, payload.requirement, payload.subject)}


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
    """Active users as {user_id, name}, for the attendee picker (no emails or roles)."""
    rows = db.execute(text("SELECT CAST(user_id AS TEXT) AS user_id, name FROM users "
                           "WHERE LOWER(status)='active' ORDER BY name")).mappings()
    return [dict(r) for r in rows]


def email_draft_defaults(db, q, user):
    """DD-012: pre-filled Send quotation form: To = enquiry email, Subject, editable body."""
    enquiry = _enquiry_row(db, q["enquiry_id"])
    email = (enquiry.get("email") or q.get("email") or "").strip()
    contact = enquiry.get("contact_person") or q.get("contact_person")
    # DD-014: the same signature as the PDF closing block (the quotation's sender snapshot).
    # Quotations saved before the snapshot existed fall back to the user sending it.
    sender = (q.get("sender_name"), q.get("sender_mobile"), q.get("sender_tel"))
    if not sender[0]:
        sender = tuple(_sender(user).values())
    body = letter.default_email_body(contact, letter.attendee_names(db, q.get("attendees")),
                                     (q.get("requirement") or "").strip() or q.get("subject"), *sender)
    return {"to": [email] if email else [], "cc": [], "subject": q.get("subject") or "",
            "body": body, "attachment_name": letter.attachment_name(q.get("quotation_number"))}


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
