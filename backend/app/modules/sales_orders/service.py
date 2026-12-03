import json
import re
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.modules.auth.names import add_names
from app.modules.enquiries.service import sync_enquiry_status
from app.modules.notifications.service import notify


def _now():
    return datetime.now(timezone.utc)


def _row(db, record_id, kind=None, lock=False):
    sql = "SELECT * FROM sales_order_records WHERE record_id=:id"
    params = {"id": str(record_id)}
    if kind:
        sql += " AND record_type=:kind"
        params["kind"] = kind
    if lock:
        sql += " FOR UPDATE"
    row = db.execute(text(sql), params).mappings().first()
    if not row:
        return None
    result = dict(row)
    result["payload"] = result["payload"] if isinstance(result["payload"], dict) else json.loads(result["payload"])
    return result


def _audit(db, row, action, actor, before=None, reason=None):
    db.execute(text("""INSERT INTO sales_order_audit
        (event_id,record_id,record_type,action,actor_id,occurred_at,before_data,after_data,reason)
        VALUES (:event,:id,:kind,:action,:actor,:at,CAST(:before AS JSONB),CAST(:after AS JSONB),:reason)"""),
        {"event": str(uuid4()), "id": row["record_id"], "kind": row["record_type"],
         "action": action, "actor": str(actor["user_id"]), "at": _now(),
         "before": json.dumps(before) if before is not None else None,
         "after": json.dumps(row["payload"]), "reason": reason})


def _save(db, kind, status, payload, actor, parent_id=None, record_id=None, action="created", before=None, reason=None):
    record_id = str(record_id or uuid4())
    now = _now()
    db.execute(text("""INSERT INTO sales_order_records
        (record_id,record_type,status,parent_id,payload,created_by,created_at,updated_at)
        VALUES (:id,:kind,:status,:parent,CAST(:payload AS JSONB),:actor,:now,:now)
        ON CONFLICT (record_id) DO UPDATE SET status=:status,payload=CAST(:payload AS JSONB),updated_at=:now"""),
        {"id": record_id, "kind": kind, "status": status, "parent": str(parent_id) if parent_id else None,
         "payload": json.dumps(payload, default=str), "actor": str(actor["user_id"]), "now": now})
    row = {"record_id": record_id, "record_type": kind, "status": status, "parent_id": str(parent_id) if parent_id else None,
           "payload": payload, "created_by": str(actor["user_id"]), "created_at": now, "updated_at": now}
    _audit(db, row, action, actor, before, reason)
    return row


def _finish(db, row, action, actor, before, reason=None):
    db.execute(text("UPDATE sales_order_records SET status=:status,payload=CAST(:payload AS JSONB),updated_at=:now WHERE record_id=:id"),
               {"status": row["status"], "payload": json.dumps(row["payload"], default=str), "now": _now(), "id": row["record_id"]})
    _audit(db, row, action, actor, before, reason)
    return row


def _commit(db, result):
    db.commit()
    return _present(db, result)


def _present(db, row):
    """F2/F21: add the creator's and actors' names to a record returned by an action.

    Runs after the commit on the response only, so stored payloads never change.
    """
    if isinstance(row, dict) and isinstance(row.get("payload"), dict):
        add_names(db, row, ("created_by",))
        add_names(db, row["payload"], (), NESTED_ACTORS)
    return row


def _assert_enquiry_access(db, enquiry_id, actor):
    enquiry = db.execute(text("""SELECT created_by_user_id,assigned_to_user_id FROM sales_enquiries
        WHERE enquiry_id=:id"""), {"id": str(enquiry_id)}).mappings().first()
    if not enquiry:
        raise HTTPException(404, "Enquiry not found")
    if actor.get("role") == "Sales" and str(actor["user_id"]) not in (
        str(enquiry["created_by_user_id"]), str(enquiry["assigned_to_user_id"])
    ):
        raise HTTPException(403, "Enquiry is not accessible to this sales employee")


def _notify_sales_team(db, enquiry_id, category, title, message, entity_type, entity_id):
    enquiry = db.execute(text("SELECT assigned_to_user_id FROM sales_enquiries WHERE enquiry_id=:id"),
                         {"id": str(enquiry_id)}).mappings().first()
    recipients = set()
    if enquiry and enquiry["assigned_to_user_id"]:
        recipients.add(str(enquiry["assigned_to_user_id"]))
    managers = db.execute(text("SELECT user_id FROM users WHERE role='Sales Manager' AND lower(status)='active'")).scalars()
    recipients.update(str(user_id) for user_id in managers)
    for user_id in recipients:
        notify(db, user_id, category, title, message, entity_type, entity_id)


MONEY = Decimal("0.01")
QUOTATION_TOTAL_FIELDS = ("subtotal", "freight", "taxable_amount", "tax_percent", "tax_amount",
                          "security_deposit", "total_amount")
# Nested payload lists whose entries carry an actor_id (F2: names are added on read only).
NESTED_ACTORS = {key: ("actor_id",) for key in (
    "review_history", "deliveries", "progress_history", "decision_history", "responses", "amendments")}


def _quotation_totals(db, quotation_id):
    if not quotation_id:
        return None
    row = db.execute(text("""SELECT quotation_number,subtotal,freight,taxable_amount,tax_percent,tax_amount,
        security_deposit,total_amount FROM quotations WHERE quotation_id=:id"""), {"id": str(quotation_id)}).mappings().first()
    if not row:
        return None
    totals = {"quotation_number": row["quotation_number"]}
    for field in QUOTATION_TOTAL_FIELDS:
        value = row.get(field)
        totals[field] = str(Decimal(str(value)).quantize(MONEY)) if value is not None else None
    return totals


def amount_check(quotation_total, document_amount):
    """F12: compare the PO/WO amount with the quotation total. Informational, never blocks the save."""
    if document_amount is None:
        return {"status": "not_provided", "quotation_amount": quotation_total, "document_amount": None,
                "difference": None, "warning": None}
    if quotation_total is None:
        return {"status": "no_quotation", "quotation_amount": None, "document_amount": str(document_amount),
                "difference": None, "warning": "No quotation is linked, so the amount was not checked"}
    quoted = Decimal(str(quotation_total)).quantize(MONEY)
    ordered = Decimal(str(document_amount)).quantize(MONEY)
    difference = (ordered - quoted).quantize(MONEY)
    matched = difference == 0
    return {"status": "matched" if matched else "mismatch", "quotation_amount": str(quoted),
            "document_amount": str(ordered), "difference": str(difference),
            "warning": None if matched else
            f"PO/WO amount {ordered} differs from the quotation total {quoted} by {difference}"}


def register_purchase_document(db: Session, data, actor):
    _assert_enquiry_access(db, data.enquiry_id, actor)
    payload = data.model_dump(mode="json")
    payload["amendments"] = []
    totals = _quotation_totals(db, data.quotation_id)
    payload["amount_check"] = amount_check(totals["total_amount"] if totals else None, data.amount)
    row = _save(db, "purchase_document", "Registered", payload, actor)
    sync_enquiry_status(db, data.enquiry_id, "purchase_document_registered", actor,
                        f"{data.document_type} {data.document_number} registered")
    return _commit(db, row)


def amend_purchase_document(db: Session, record_id, data, actor):
    row = _row(db, record_id, "purchase_document", lock=True)
    if not row:
        raise HTTPException(404, "PO/WO document not found")
    _assert_enquiry_access(db, row["payload"]["enquiry_id"], actor)
    before = deepcopy(row["payload"])
    amendment = {**data.model_dump(mode="json"), "actor_id": str(actor["user_id"]), "recorded_at": _now().isoformat()}
    row["payload"]["amendments"].append(amendment)
    return _commit(db, _finish(db, row, "purchase_document_amended", actor, before, data.details))


def list_records(db: Session, kind=None, status=None, enquiry_id=None, actor=None):
    clauses, params = [], {}
    if kind:
        clauses.append("record_type=:kind"); params["kind"] = kind
    if status:
        clauses.append("status=:status"); params["status"] = status
    sql = "SELECT * FROM sales_order_records"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY created_at DESC"
    rows = db.execute(text(sql), params).mappings().all()
    results = []
    for raw in rows:
        row = dict(raw)
        row["payload"] = row["payload"] if isinstance(row["payload"], dict) else json.loads(row["payload"])
        if enquiry_id and row["payload"].get("enquiry_id") != str(enquiry_id):
            continue
        if actor and row["payload"].get("enquiry_id"):
            try:
                _assert_enquiry_access(db, row["payload"]["enquiry_id"], actor)
            except HTTPException as exc:
                if exc.status_code in (403, 404):
                    continue
                raise
        results.append(row)
    if results:
        add_names(db, results, ("created_by",))
        add_names(db, [row["payload"] for row in results], (), NESTED_ACTORS)
    return results


def _quotation_family(number):
    return re.sub(r"-R\d+$", "", str(number or ""))


def _assert_sor_quotation(db, doc, data):
    """The SOR must use the PO/WO's quotation, or the latest revision of it (for example
    the revision created after a commercial Change Request)."""
    po_quotation_id = doc["payload"].get("quotation_id")
    if not po_quotation_id:
        raise HTTPException(400, "PO/WO has no linked quotation, so an SOR cannot be created from it")
    quotation = db.execute(text("""SELECT quotation_id,quotation_number,enquiry_id FROM quotations
        WHERE quotation_id=:id"""), {"id": str(data.quotation_id)}).mappings().first()
    if not quotation:
        raise HTTPException(404, "Quotation not found")
    if str(quotation["enquiry_id"]) != str(data.enquiry_id):
        raise HTTPException(400, "Quotation belongs to a different enquiry")
    if str(data.quotation_id) == str(po_quotation_id):
        return
    po_quotation = db.execute(text("SELECT quotation_number FROM quotations WHERE quotation_id=:id"),
                              {"id": str(po_quotation_id)}).mappings().first()
    from app.modules.quotations.service import get_quotation
    if (po_quotation
            and _quotation_family(quotation["quotation_number"]) == _quotation_family(po_quotation["quotation_number"])
            and get_quotation(db, str(data.quotation_id)).get("is_latest_revision")):
        return
    raise HTTPException(400, "SOR must use the quotation linked to the PO/WO or its latest revision")


def create_sor(db: Session, data, actor):
    _assert_enquiry_access(db, data.enquiry_id, actor)
    doc = _row(db, data.purchase_document_id, "purchase_document")
    if not doc:
        raise HTTPException(404, "PO/WO document not found")
    if str(doc["payload"].get("enquiry_id")) != str(data.enquiry_id):
        raise HTTPException(400, "PO/WO document belongs to a different enquiry")
    _assert_sor_quotation(db, doc, data)
    if data.change_request_id:
        request = _row(db, data.change_request_id, "change_request")
        if not request or request["status"] != "Approved":
            raise HTTPException(400, "SOR must reference an approved Change Request")
    if data.previous_sor_id:
        prev = _row(db, data.previous_sor_id, "sor")
        if not prev or prev["status"] != "Rejected":
            raise HTTPException(400, "A new SOR can only link to a rejected SOR")
    payload = data.model_dump(mode="json")
    payload["items"] = [{"item_id": str(uuid4()), **item} for item in payload["items"]]
    number = db.execute(text("SELECT 'SOR-' || to_char(CURRENT_DATE,'YYYY') || '-' || lpad(nextval('sales_sor_number_seq')::text,6,'0') AS n")).scalar_one()
    payload["sor_number"] = number
    payload["review_history"] = []
    payload["deliveries"] = []
    # F12: snapshot the quotation's totals and the PO/WO amount, so the SOR shows basic and total values as ordered.
    payload["quotation_totals"] = _quotation_totals(db, data.quotation_id)
    payload["purchase_document_amount"] = doc["payload"].get("amount")
    row = _save(db, "sor", "Pending Review", payload, actor, data.previous_sor_id)
    reason = f"SOR {number} created"
    if data.previous_sor_id:
        reason += f", replacing rejected SOR {prev['payload']['sor_number']}"
    sync_enquiry_status(db, data.enquiry_id, "sor_created", actor, reason)
    return _commit(db, row)


def review_sor(db: Session, record_id, data, actor):
    row = _row(db, record_id, "sor", lock=True)
    if not row:
        raise HTTPException(404, "SOR not found")
    if row["status"] != "Pending Review":
        raise HTTPException(409, "Only a pending SOR can be reviewed")
    before = deepcopy(row["payload"])
    entry = {**data.model_dump(mode="json"), "actor_id": str(actor["user_id"]), "at": _now().isoformat()}
    row["payload"]["review_history"].append(entry)
    row["status"] = data.decision
    _finish(db, row, "sor_reviewed", actor, before, data.remarks)
    sor_number = row["payload"]["sor_number"]
    if data.decision == "Approved":
        sync_enquiry_status(db, row["payload"]["enquiry_id"], "sor_approved", actor, f"SOR {sor_number} approved")
    else:
        sync_enquiry_status(db, row["payload"]["enquiry_id"], "sor_rejected", actor,
                            f"SOR {sor_number} rejected ({data.rejection_category}): {data.remarks.strip()}")
    _notify_sales_team(db, row["payload"]["enquiry_id"], "sor_review",
                       f"SOR {data.decision.lower()}", data.remarks or f"SOR {row['payload']['sor_number']} was approved.",
                       "sor", record_id)
    return _commit(db, row)


def create_change_request(db: Session, data, actor):
    _assert_enquiry_access(db, data.enquiry_id, actor)
    previous = _row(db, data.previous_sor_id, "sor")
    if not previous or previous["status"] != "Rejected":
        raise HTTPException(400, "Change Requests must refer to a rejected SOR")
    if str(previous["payload"].get("enquiry_id")) != str(data.enquiry_id):
        raise HTTPException(400, "SOR belongs to a different enquiry")
    payload = data.model_dump(mode="json")
    payload["decision_history"] = []
    payload["approval_status"] = "Pending Manager Review"
    payload["execution_status"] = "Not Started"
    row = _save(db, "change_request", "Pending Manager Review", payload, actor, data.previous_sor_id)
    _notify_sales_team(db, data.enquiry_id, "change_request", "Change Request submitted",
                       f"Change Request {row['record_id']} is ready for Manager review.", "change_request", row["record_id"])
    return _commit(db, row)


def decide_change_request(db: Session, record_id, data, actor):
    row = _row(db, record_id, "change_request", lock=True)
    if not row:
        raise HTTPException(404, "Change Request not found")
    if row["status"] not in ("Pending Manager Review", "Clarification Requested"):
        raise HTTPException(409, "Change Request is not awaiting a decision")
    before = deepcopy(row["payload"])
    row["payload"]["decision_history"].append({**data.model_dump(mode="json"), "actor_id": str(actor["user_id"]), "at": _now().isoformat()})
    row["status"] = {"Approved": "Approved", "Rejected": "Rejected", "Clarification": "Clarification Requested"}[data.decision]
    row["payload"]["approval_status"] = row["status"]
    if data.decision == "Approved" and row["payload"].get("category") == "Commercial":
        previous_sor = _row(db, row["payload"]["previous_sor_id"], "sor")
        quote_id = previous_sor["payload"].get("quotation_id") if previous_sor else None
        if not quote_id:
            raise HTTPException(409, "Commercial Change Request cannot be approved because the rejected SOR has no linked quotation")
        from app.modules.quotations.service import create_revision
        revision = create_revision(
            db, quote_id, actor,
            revision_reason=f"Commercial Change Request {record_id}: {row['payload']['details']}",
            commit=False, allow_won=True,
        )
        row["payload"]["draft_quotation_revision_id"] = str(revision["quotation_id"])
        row["payload"]["draft_quotation_revision_number"] = revision["quotation_number"]
        row["payload"]["execution_status"] = "Quotation Revision Draft Created"
    elif data.decision == "Approved":
        row["payload"]["execution_status"] = "Sales Handling"
    elif data.decision == "Rejected":
        row["payload"]["execution_status"] = "Closed"
    return _commit(db, _finish(db, row, "change_request_decided", actor, before, data.remarks))


def respond_to_change_request(db: Session, record_id, data, actor):
    row = _row(db, record_id, "change_request", lock=True)
    if not row:
        raise HTTPException(404, "Change Request not found")
    _assert_enquiry_access(db, row["payload"]["enquiry_id"], actor)
    if row["status"] != "Clarification Requested":
        raise HTTPException(409, "Change Request is not awaiting clarification")
    before = deepcopy(row["payload"])
    row["payload"].setdefault("responses", []).append({
        "response": data.response.strip(), "actor_id": str(actor["user_id"]), "at": _now().isoformat()
    })
    row["status"] = "Pending Manager Review"
    row["payload"]["approval_status"] = "Pending Manager Review"
    return _commit(db, _finish(db, row, "change_request_resubmitted", actor, before))


def create_delivery(db: Session, record_id, data, actor):
    row = _row(db, record_id, "sor", lock=True)
    if not row:
        raise HTTPException(404, "SOR not found")
    if row["status"] not in ("Approved", "Partially Delivered"):
        raise HTTPException(409, "Deliveries require an approved SOR")
    before = deepcopy(row["payload"])
    items = {item["item_id"]: item for item in row["payload"]["items"]}
    delivered = {key: Decimal("0") for key in items}
    for delivery in row["payload"]["deliveries"]:
        for key, value in delivery["quantities"].items():
            delivered[key] += Decimal(str(value))
    for key, quantity in data.quantities.items():
        if key not in items:
            raise HTTPException(400, f"Unknown SOR item: {key}")
        if delivered[key] + quantity > Decimal(str(items[key]["quantity"])):
            raise HTTPException(400, f"Delivery exceeds ordered quantity for item {key}")
    entry = {**data.model_dump(mode="json"), "delivery_id": str(uuid4()), "actor_id": str(actor["user_id"]), "created_at": _now().isoformat()}
    row["payload"]["deliveries"].append(entry)
    remaining = sum((Decimal(str(i["quantity"])) for i in items.values()), Decimal(0)) - sum(delivered.values()) - sum(data.quantities.values())
    row["status"] = "Delivered" if remaining == 0 else "Partially Delivered"
    row["payload"]["order_status"] = row["status"]
    _finish(db, row, "delivery_recorded", actor, before)
    _notify_sales_team(db, row["payload"]["enquiry_id"], "delivery", "Delivery recorded",
                       f"Delivery recorded for SOR {row['payload']['sor_number']}.", "sor", record_id)
    return _commit(db, row)


def update_order_progress(db: Session, record_id, data, actor):
    row = _row(db, record_id, "sor", lock=True)
    if not row:
        raise HTTPException(404, "SOR not found")
    if row["status"] not in ("Approved", "Partially Delivered", "Delivered"):
        raise HTTPException(409, "Order progress requires an approved SOR")
    before = deepcopy(row["payload"])
    row["payload"].setdefault("progress_history", []).append({
        **data.model_dump(mode="json"),
        "actor_id": str(actor["user_id"]),
        "recorded_at": _now().isoformat(),
    })
    row["payload"]["order_status"] = data.status.strip()
    _finish(db, row, "order_progress_updated", actor, before, data.details)
    _notify_sales_team(db, row["payload"]["enquiry_id"], "delivery", "Order progress updated",
                       f"{data.milestone}: {data.status}.", "sor", record_id)
    return _commit(db, row)


def record_history(db: Session, record_id, actor):
    record = _row(db, record_id)
    if not record:
        raise HTTPException(404, "Order record not found")
    _assert_enquiry_access(db, record["payload"]["enquiry_id"], actor)
    rows = [dict(item) for item in db.execute(text("""
        SELECT action, actor_id, occurred_at, before_data, after_data, reason
        FROM sales_order_audit WHERE record_id=:id ORDER BY occurred_at, event_id
    """), {"id": str(record_id)}).mappings()]
    return add_names(db, rows, ("actor_id",)) if rows else rows
