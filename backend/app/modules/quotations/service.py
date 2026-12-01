from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4
from datetime import datetime, timedelta, timezone
import json
import re

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.auth.scoping import is_store, store_quotation_clause
from app.modules.enquiries.service import sync_enquiry_status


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
    h["scope_clauses"] = _decode_json_value(h.get("scope_json"), [])

    return h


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


def _insert_items(db, qid, items):
    for n, item in enumerate(items, 1):
        d = item.model_dump() if hasattr(item, "model_dump") else item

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

    subtotal, taxable, tax, total = _totals(
        items,
        payload.freight,
        payload.tax_percent,
        payload.security_deposit,
    )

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
                scope_json,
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
                :scope,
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
            "terms": _json(payload.terms),
            "scope": _json(payload.scope_clauses),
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
def _history(db, qid, old, new, user, notes=None):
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
        },
    )


def update_draft(db, qid, payload, user):
    # The only in-place edit. DD-004 relies on it staying Draft-only: commercial
    # changes to a sent quotation must be made through a revision.
    old = get_quotation(db, qid)

    if old["status"] != "Draft":
        raise HTTPException(
            status_code=409,
            detail="Only Draft quotations can be edited",
        )

    data = payload.model_dump(exclude_unset=True)
    items = data.pop("items", None)

    cols = {
        "subject": "subject",
        "requirement": "requirement",
        "validity_days": "validity_days",
        "tax_percent": "tax_percent",
        "freight": "freight",
        "security_deposit": "security_deposit",
        "tax_type": "tax_type",
    }

    for key in ("terms", "scope_clauses"):
        if key in data:
            data[key + "_json"] = _json(
                data.pop(key)
            )

    if items is not None:
        data["items"] = items

    if items is not None:
        db.execute(
            text(
                "DELETE FROM quotation_items "
                "WHERE quotation_id=:id"
            ),
            {"id": qid},
        )

        _insert_items(db, qid, items)

    for k in data:
        if k not in cols and k not in (
            "terms_json",
            "scope_json",
        ):
            raise HTTPException(
                status_code=422,
                detail="Unsupported field",
            )

    sets = (
        [
            f"{k}=:v_{k}"
            for k in data
            if k in cols
        ]
        + [
            f"{k}=:v_{k}"
            for k in data
            if k in ("terms_json", "scope_json")
        ]
    )

    params = {"id": qid}

    params.update(
        {
            f"v_{k}": v
            for k, v in data.items()
            if k != "items"
        }
    )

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

    latest = _fetch(db, qid)

    subtotal, taxable, tax, total = _totals(
        latest["items"],
        latest["freight"],
        latest["tax_percent"],
        latest["security_deposit"],
    )

    db.execute(
        text(
            """
            UPDATE quotations
            SET
                subtotal=:s,
                total_basic_amount=:basic,
                taxable_amount=:b,
                tax_amount=:t,
                total_amount=:tot,
                updated_at=CURRENT_TIMESTAMP
            WHERE quotation_id=:id
            """
        ),
        {
            "id": qid,
            "s": subtotal,
            "basic": money(
                taxable + money(latest["security_deposit"])
            ),
            "b": taxable,
            "t": tax,
            "tot": total,
        },
    )

    db.commit()

    return get_quotation(db, qid)


def confirm_sent(db, qid, payload, user):
    q = get_quotation(db, qid)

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

    sent = payload.sent_at or datetime.now(timezone.utc)

    follow = (
        payload.follow_up_at
        or sent + timedelta(days=3)
    )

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

    _history(
        db,
        qid,
        q["status"],
        "Sent",
        user,
        "Sent confirmation recorded",
    )

    # Update enquiry status only when its workflow permits it.
    sync_enquiry_status(db, q["enquiry_id"], "quotation_sent", user,
                        f"Quotation {q['quotation_number']} sent to {payload.recipient}")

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
            from app.modules.notifications.service import notify
            managers = db.execute(text("SELECT user_id FROM users WHERE role='Sales Manager' AND lower(status)='active'")).scalars()
            for manager_id in managers:
                notify(db, manager_id, "quotation_approval", "Quotation approval requested",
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


def create_revision(db, qid, user, revision_reason=None, *, commit=True, allow_won=False):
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
                scope_json,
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
                :scope,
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
            "terms": _json(q["terms"]),
            "scope": _json(q["scope_clauses"]),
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
        "Superseded by " + new_num,
    )

    if commit:
        db.commit()

    return get_quotation(db, new_id)
def history(db, qid):
    get_quotation(db, qid)

    return [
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
