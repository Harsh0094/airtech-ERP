
import json
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.auth.names import add_names
from app.modules.auth.scoping import is_store, store_enquiry_clause
from app.modules.enquiries.schemas import LOST_REASONS
from app.modules.enquiries.utils import generate_enquiry_number
from app.modules.notifications.service import notify


def create_enquiry(db: Session, enquiry_data: dict, current_user: dict):
    enquiry_id = str(uuid4())
    enquiry_number = generate_enquiry_number(db)

    query = text("""
        INSERT INTO sales_enquiries (
            enquiry_id,
            enquiry_number,
            customer_id,
            customer_name,
            company_name,
            contact_person,
            contact_designation,
            email,
            phone_country_code,
            phone,
            landline_number,
            meeting_with,
            address,
            site_name,
            site_address,
            enquiry_type,
            enquiry_category,
            requirement,
            source,
            created_by_user_id,
            created_by_name,
            status,
            next_follow_up_at,
            remarks,
            contact_id,
            created_at,
            updated_at
        )
        VALUES (
            :enquiry_id,
            :enquiry_number,
            :customer_id,
            :customer_name,
            :company_name,
            :contact_person,
            :contact_designation,
            :email,
            :phone_country_code,
            :phone,
            :landline_number,
            CAST(:meeting_with AS jsonb),
            :address,
            :site_name,
            :site_address,
            :enquiry_type,
            :enquiry_category,
            :requirement,
            :source,
            :created_by_user_id,
            :created_by_name,
            'New',
            :next_follow_up_at,
            :remarks,
            :contact_id,
            CURRENT_TIMESTAMP,
            CURRENT_TIMESTAMP
        )
        RETURNING *
    """)

    meeting_with = enquiry_data.get("meeting_with")

    values = {
        **enquiry_data,
        "meeting_with": json.dumps(meeting_with) if meeting_with is not None else None,
        "enquiry_id": enquiry_id,
        "enquiry_number": enquiry_number,
        "created_by_user_id": current_user["user_id"],
        "created_by_name": current_user.get("full_name") or current_user.get("name"),
    }

    result = db.execute(query, values)
    new_enquiry = result.mappings().first()
    _record_status_change(db, enquiry_id, None, "New", current_user, None, "enquiry_created")

    recipients = db.execute(text("""SELECT user_id FROM users WHERE role IN ('Admin','Sales Manager')
        AND lower(status)='active'""")).scalars()
    for user_id in recipients:
        notify(db, user_id, "assignment", "New enquiry in assignment queue",
               f"Enquiry {enquiry_number} is waiting for assignment.", "enquiry", enquiry_id)

    db.commit()

    return new_enquiry


def get_enquiries(db: Session, current_user=None):
    scope = ""
    params = {}
    if current_user and current_user.get("role") == "Sales":
        scope = "WHERE created_by_user_id=:user_id OR assigned_to_user_id=:user_id"
        params["user_id"] = str(current_user["user_id"])
    elif is_store(current_user):
        scope = "WHERE " + store_enquiry_clause()
    query = text(f"""
        SELECT *
        FROM sales_enquiries
        {scope}
        ORDER BY created_at DESC
    """)

    result = db.execute(query, params)

    return result.mappings().all()


def get_enquiry_by_id(db: Session, enquiry_id: str, current_user=None):
    scope = ""
    params = {"enquiry_id": enquiry_id}
    if current_user and current_user.get("role") == "Sales":
        scope = "AND (created_by_user_id=:user_id OR assigned_to_user_id=:user_id)"
        params["user_id"] = str(current_user["user_id"])
    elif is_store(current_user):
        scope = "AND " + store_enquiry_clause()
    query = text(f"""
        SELECT *
        FROM sales_enquiries
        WHERE enquiry_id = :enquiry_id
        {scope}
    """)

    result = db.execute(query, params)

    return result.mappings().first()


def update_enquiry(db: Session, enquiry_id: str, enquiry_data: dict):
    # Fields allowed to be updated through the general PUT endpoint.
    # Assignment fields are intentionally excluded.
    allowed_fields = {
        "customer_id",
        "customer_name",
        "company_name",
        "contact_person",
        "contact_designation",
        "email",
        "phone_country_code",
        "phone",
        "landline_number",
        "meeting_with",
        "address",
        "site_name",
        "site_address",
        "enquiry_type",
        "enquiry_category",
        "requirement",
        "source",
        "next_follow_up_at",
        "remarks",
        "contact_id",
    }

    update_data = {
        key: value
        for key, value in enquiry_data.items()
        if key in allowed_fields
    }

    if not update_data:
        return get_enquiry_by_id(db, enquiry_id)

    if "meeting_with" in update_data:
        update_data["meeting_with"] = (
            json.dumps(update_data["meeting_with"])
            if update_data["meeting_with"] is not None
            else None
        )

    set_clauses = []

    for field in update_data:
        if field == "meeting_with":
            set_clauses.append(
                f"{field} = CAST(:{field} AS jsonb)"
            )
        else:
            set_clauses.append(
                f"{field} = :{field}"
            )

    set_clauses.append("updated_at = CURRENT_TIMESTAMP")

    query = text(f"""
        UPDATE sales_enquiries
        SET {", ".join(set_clauses)}
        WHERE enquiry_id = :enquiry_id
        RETURNING *
    """)

    update_data["enquiry_id"] = enquiry_id

    result = db.execute(query, update_data)
    updated_enquiry = result.mappings().first()

    db.commit()

    return updated_enquiry


def assign_enquiry(db, enquiry_id, assigned_to_user_id, current_user=None):
    # Check if enquiry exists
    enquiry = get_enquiry_by_id(db, enquiry_id)

    if not enquiry:
        return None, "Enquiry not found"

    # Verify the assigned user exists and is active
    user_query = text("""
        SELECT user_id, name, status
        FROM users
        WHERE user_id = :user_id
    """)

    user_result = db.execute(
        user_query,
        {"user_id": assigned_to_user_id}
    ).fetchone()

    if not user_result:
        return None, "User not found"

    if user_result.status != "Active":
        return None, "User is inactive and cannot be assigned"

    # Update assignment
    update_query = text("""
        UPDATE sales_enquiries
        SET assigned_to_user_id = :user_id,
            assigned_to_name = :user_name,
            updated_at = CURRENT_TIMESTAMP
        WHERE enquiry_id = :enquiry_id
        RETURNING *
    """)

    result = db.execute(
        update_query,
        {
            "user_id": assigned_to_user_id,
            "user_name": user_result.name,
            "enquiry_id": enquiry_id,
        },
    ).fetchone()

    db.execute(text("""INSERT INTO sales_enquiry_assignment_history
        (assignment_event_id,enquiry_id,previous_owner_id,new_owner_id,assigned_by_user_id,assigned_at)
        VALUES (:event,:enquiry,:previous,:new,:actor,CURRENT_TIMESTAMP)"""), {
        "event": str(uuid4()), "enquiry": str(enquiry_id),
        "previous": str(enquiry.assigned_to_user_id) if enquiry.assigned_to_user_id else None,
        "new": str(assigned_to_user_id),
        "actor": str(current_user["user_id"]) if current_user else str(assigned_to_user_id),
    })

    notify(db, assigned_to_user_id, "assignment", "Enquiry assigned to you",
           f"Enquiry {enquiry.enquiry_number} has been assigned to you.", "enquiry", enquiry_id)

    db.commit()

    return result, None


# ==============================
# ENQUIRY LIFECYCLE FUNCTIONS
# ==============================

ALLOWED_STATUS_TRANSITIONS = {
    "New": [
        "Quotation in Progress",
        "On Hold",
    ],
    "Quotation in Progress": [
        "Quotation Sent",
        "On Hold",
    ],
    "Quotation Sent": [
        "Follow-up",
        "Customer Confirmed",
        "On Hold",
    ],
    "Follow-up": [
        "Quotation Sent",
        "Customer Confirmed",
        "On Hold",
    ],
    "Customer Confirmed": [
        "PO Sent",
        "On Hold",
    ],
    "PO Sent": [
        "Order Requested",
        "On Hold",
    ],
    "Order Requested": [
        "Won",
        "Order Rejected – Sales Follow-up",
        "On Hold",
    ],
    "Order Rejected – Sales Follow-up": [
        "Quotation in Progress",
        "Quotation Sent",
        "Follow-up",
        "Order Requested",  # new SOR after a rejection (DD-002)
        "On Hold",
    ],
    "On Hold": [
        "New",
        "Quotation in Progress",
        "Quotation Sent",
        "Follow-up",
        "Customer Confirmed",
        "PO Sent",
        "Order Requested",
        "Order Rejected – Sales Follow-up",
    ],
}

CLOSED_STATUSES = {
    "Lost",
    "Won",
    "Expired",
}


def _statuses_allowing(target):
    return tuple(source for source, targets in ALLOWED_STATUS_TRANSITIONS.items() if target in targets)


# Automatic enquiry status changes (docs/DESIGN_DECISIONS.md DD-001, DD-002).
# event -> (source statuses, target status). A rule fires only when the
# enquiry's current status is one of its sources, otherwise the enquiry is left
# unchanged. Every source -> target pair is an allowed manual transition.
AUTO_STATUS_RULES = {
    # DD-002: from every open status the transition table allows (New,
    # On Hold, Order Rejected – Sales Follow-up).
    "quotation_created": (_statuses_allowing("Quotation in Progress"), "Quotation in Progress"),
    "quotation_sent": (("Quotation in Progress", "Follow-up"), "Quotation Sent"),
    "quotation_won": (("Quotation Sent", "Follow-up"), "Customer Confirmed"),
    # DD-001. sor_created also fires from Order Rejected – Sales Follow-up,
    # i.e. a new SOR after a rejection (DD-002, amended).
    "purchase_document_registered": (("Customer Confirmed",), "PO Sent"),
    "sor_created": (("PO Sent", "Order Rejected – Sales Follow-up"), "Order Requested"),
    "sor_approved": (("Order Requested",), "Won"),
    # DD-002
    "sor_rejected": (("Order Requested",), "Order Rejected – Sales Follow-up"),
}


def _record_status_change(db, enquiry_id, previous_status, new_status, actor, reason, source):
    """Append one row to the enquiry status history (DD-003). Caller commits."""
    db.execute(text("""
        INSERT INTO sales_enquiry_status_history
            (history_id,enquiry_id,previous_status,new_status,changed_by_user_id,changed_at,reason,source)
        VALUES (:id,:enquiry_id,:previous,:new,:actor,clock_timestamp(),:reason,:source)
    """), {
        "id": str(uuid4()), "enquiry_id": str(enquiry_id), "previous": previous_status,
        "new": new_status, "actor": str(actor["user_id"]), "reason": reason, "source": source,
    })


def _apply_status(db, enquiry_id, previous_status, new_status, actor, reason, source):
    """Set the status, stamp won_at on Won (DD-003), and record history. Caller commits."""
    row = db.execute(text("""
        UPDATE sales_enquiries
        SET status = :new_status,
            won_at = CASE WHEN :is_won THEN CURRENT_TIMESTAMP ELSE won_at END,
            updated_at = CURRENT_TIMESTAMP
        WHERE enquiry_id = :enquiry_id
        RETURNING *
    """), {"new_status": new_status, "is_won": new_status == "Won", "enquiry_id": str(enquiry_id)}).mappings().first()
    _record_status_change(db, enquiry_id, previous_status, new_status, actor, reason, source)
    return row


def sync_enquiry_status(db, enquiry_id, event, actor, reason=None):
    """Apply the automatic status rule for an event inside the caller's transaction.

    Returns the new status, or None when the enquiry was not in a source status.
    The caller commits.
    """
    sources, target = AUTO_STATUS_RULES[event]
    current = db.execute(text("SELECT status FROM sales_enquiries WHERE enquiry_id=:id FOR UPDATE"),
                         {"id": str(enquiry_id)}).scalar_one_or_none()
    if current not in sources:
        return None
    _apply_status(db, enquiry_id, current, target, actor, reason, event)
    return target


def enquiry_status_history(db, enquiry_id):
    rows = [dict(row) for row in db.execute(text("""SELECT previous_status,new_status,changed_by_user_id,
        changed_at,reason,source FROM sales_enquiry_status_history WHERE enquiry_id=:id
        ORDER BY changed_at,history_id"""), {"id": str(enquiry_id)}).mappings()]
    return add_names(db, rows, ("changed_by_user_id",)) if rows else rows


def update_enquiry_status(db, enquiry_id, new_status, current_user, reason=None):
    enquiry = get_enquiry_by_id(db, enquiry_id)

    if not enquiry:
        return None, "Enquiry not found"

    current_status = enquiry.status

    # Closed enquiries cannot be changed through normal status updates
    if current_status in CLOSED_STATUSES:
        return None, f"{current_status} enquiry is closed"

    # Lost must be handled through the dedicated Lost function
    if new_status == "Lost":
        return None, "Use the dedicated Lost enquiry endpoint"

    allowed_statuses = ALLOWED_STATUS_TRANSITIONS.get(
        current_status,
        [],
    )

    if new_status not in allowed_statuses:
        return (
            None,
            f"Invalid status transition: "
            f"{current_status} -> {new_status}",
        )

    updated_enquiry = _apply_status(
        db, enquiry_id, current_status, new_status, current_user, reason, "manual"
    )

    db.commit()

    return updated_enquiry, None


def mark_enquiry_lost(
    db,
    enquiry_id,
    lost_reason,
    lost_reason_details,
    remarks,
    current_user,
    *,
    commit=True,
):
    enquiry = get_enquiry_by_id(db, enquiry_id)

    if not enquiry:
        return None, "Enquiry not found"

    if enquiry.status in CLOSED_STATUSES:
        return None, f"{enquiry.status} enquiry is already closed"

    if lost_reason not in LOST_REASONS:
        return None, "Invalid Lost Reason"

    # Require specific details for every Lost enquiry
    if not lost_reason_details or not lost_reason_details.strip():
        return None, "Lost reason details are mandatory"

    if not remarks or not remarks.strip():
        return None, "Lost remarks are mandatory"

    query = text("""
        UPDATE sales_enquiries
        SET status = 'Lost',
            lost_reason = :lost_reason,
            lost_reason_details = :lost_reason_details,
            remarks = :remarks,
            lost_at = CURRENT_TIMESTAMP,
            lost_by_user_id = :lost_by_user_id,
            updated_at = CURRENT_TIMESTAMP
        WHERE enquiry_id = :enquiry_id
        RETURNING *
    """)

    result = db.execute(
        query,
        {
            "enquiry_id": enquiry_id,
            "lost_reason": lost_reason,
            "lost_reason_details": lost_reason_details.strip(),
            "remarks": remarks.strip(),
            "lost_by_user_id": current_user["user_id"],
        },
    )

    updated_enquiry = result.mappings().first()

    db.execute(text("""INSERT INTO sales_enquiry_lost_cycles
        (lost_cycle_id,enquiry_id,lost_reason,lost_reason_details,lost_remarks,lost_at,lost_by_user_id)
        VALUES (:id,:enquiry_id,:reason,:details,:remarks,:lost_at,:actor)"""), {
        "id": str(uuid4()), "enquiry_id": enquiry_id, "reason": lost_reason,
        "details": lost_reason_details.strip(), "remarks": remarks.strip(),
        "lost_at": updated_enquiry["lost_at"], "actor": str(current_user["user_id"]),
    })
    _record_status_change(db, enquiry_id, enquiry.status, "Lost", current_user,
                          f"{lost_reason}: {lost_reason_details.strip()}", "marked_lost")

    if commit:
        db.commit()

    return updated_enquiry, None


def reopen_enquiry(
    db,
    enquiry_id,
    reopen_note,
    current_user,
    assignment="Restore Previous Owner",
    assigned_to_user_id=None,
):
    enquiry = get_enquiry_by_id(db, enquiry_id)

    if not enquiry:
        return None, "Enquiry not found"

    if enquiry.status != "Lost":
        return None, "Only Lost enquiries can be reopened"

    if not reopen_note or not reopen_note.strip():
        return None, "Reopening note is mandatory"

    owner_id = enquiry.assigned_to_user_id
    owner_name = enquiry.assigned_to_name
    if assignment == "Leave Unassigned":
        owner_id, owner_name = None, None
    elif assignment == "Assign New":
        assignee = db.execute(text("SELECT user_id,name,status FROM users WHERE user_id=:id"),
                              {"id": str(assigned_to_user_id)}).mappings().first()
        if not assignee or str(assignee["status"]).lower() != "active":
            return None, "Assigned user not found or inactive"
        owner_id, owner_name = assignee["user_id"], assignee["name"]

    query = text("""
        UPDATE sales_enquiries
        SET status = 'New',
            reopen_note = :reopen_note,
            reopened_at = CURRENT_TIMESTAMP,
            reopened_by_user_id = :reopened_by_user_id,
            assigned_to_user_id = :assigned_to_user_id,
            assigned_to_name = :assigned_to_name,
            updated_at = CURRENT_TIMESTAMP
        WHERE enquiry_id = :enquiry_id
        RETURNING *
    """)

    result = db.execute(
        query,
        {
            "enquiry_id": enquiry_id,
            "reopen_note": reopen_note.strip(),
            "reopened_by_user_id": current_user["user_id"],
            "assigned_to_user_id": owner_id,
            "assigned_to_name": owner_name,
        },
    )

    reopened_enquiry = result.mappings().first()
    _record_status_change(db, enquiry_id, "Lost", "New", current_user, reopen_note.strip(), "reopened")

    if str(enquiry.assigned_to_user_id or "") != str(owner_id or ""):
        db.execute(text("""INSERT INTO sales_enquiry_assignment_history
            (assignment_event_id,enquiry_id,previous_owner_id,new_owner_id,assigned_by_user_id,assigned_at)
            VALUES (:event,:enquiry,:previous,:new,:actor,CURRENT_TIMESTAMP)"""), {
            "event": str(uuid4()), "enquiry": str(enquiry_id),
            "previous": str(enquiry.assigned_to_user_id) if enquiry.assigned_to_user_id else None,
            "new": str(owner_id) if owner_id else None,
            "actor": str(current_user["user_id"]),
        })
    if owner_id:
        notify(db, owner_id, "assignment", "Lost enquiry reopened",
               f"Enquiry {enquiry.enquiry_number} was reopened and assigned to you.", "enquiry", enquiry_id)

    db.execute(text("""UPDATE sales_enquiry_lost_cycles
        SET reopened_at=CURRENT_TIMESTAMP,reopened_by_user_id=:actor,reopen_reason=:reason
        WHERE lost_cycle_id=(SELECT lost_cycle_id FROM sales_enquiry_lost_cycles
            WHERE enquiry_id=:enquiry_id AND reopened_at IS NULL
            ORDER BY lost_at DESC LIMIT 1)"""), {
        "actor": str(current_user["user_id"]), "reason": reopen_note.strip(), "enquiry_id": enquiry_id,
    })

    db.commit()

    return reopened_enquiry, None


def get_lost_enquiries(db, lost_from=None, lost_to=None, reason=None, employee_id=None, customer=None,
                       current_user=None, amount_min=None, amount_max=None):
    clauses = ["e.status='Lost'"]
    params = {}
    if lost_from:
        clauses.append("e.lost_at >= :lost_from"); params["lost_from"] = lost_from
    if lost_to:
        clauses.append("e.lost_at < :lost_to"); params["lost_to"] = lost_to
    if reason:
        clauses.append("e.lost_reason=:reason"); params["reason"] = reason
    if employee_id:
        clauses.append("e.assigned_to_user_id=:employee_id"); params["employee_id"] = str(employee_id)
    if customer:
        clauses.append("(e.customer_name ILIKE :customer OR e.company_name ILIKE :customer)")
        params["customer"] = f"%{customer}%"
    if amount_min is not None:
        clauses.append("COALESCE(q.amount,0)>=:amount_min"); params["amount_min"] = amount_min
    if amount_max is not None:
        clauses.append("COALESCE(q.amount,0)<=:amount_max"); params["amount_max"] = amount_max
    if current_user and current_user.get("role") == "Sales":
        clauses.append("(e.created_by_user_id=:access_user OR e.assigned_to_user_id=:access_user)")
        params["access_user"] = str(current_user["user_id"])
    return [dict(row) for row in db.execute(text("""SELECT e.enquiry_id,e.enquiry_number,e.customer_name,
        e.company_name,e.lost_reason,e.lost_at,e.assigned_to_user_id,e.assigned_to_name,e.remarks AS lost_remarks,
        COALESCE(q.amount,0) AS quotation_amount,a.last_activity
        FROM sales_enquiries e
        LEFT JOIN LATERAL (SELECT MAX(total_amount) AS amount FROM quotations WHERE enquiry_id=e.enquiry_id) q ON TRUE
        LEFT JOIN LATERAL (SELECT MAX(created_at) AS last_activity FROM sales_activities WHERE enquiry_id=e.enquiry_id) a ON TRUE
        WHERE """ + " AND ".join(clauses) + " ORDER BY e.lost_at DESC"), params).mappings()]


def enquiry_assignment_history(db, enquiry_id):
    rows = [dict(row) for row in db.execute(text("""SELECT previous_owner_id,new_owner_id,assigned_by_user_id,assigned_at
        FROM sales_enquiry_assignment_history WHERE enquiry_id=:id ORDER BY assigned_at"""),
        {"id": str(enquiry_id)}).mappings()]
    return add_names(db, rows, ("previous_owner_id", "new_owner_id", "assigned_by_user_id")) if rows else rows


def enquiry_lost_cycles(db, enquiry_id):
    rows = [dict(row) for row in db.execute(text("""SELECT lost_reason,lost_reason_details,lost_remarks,lost_at,
        lost_by_user_id,reopened_at,reopened_by_user_id,reopen_reason
        FROM sales_enquiry_lost_cycles WHERE enquiry_id=:id ORDER BY lost_at"""),
        {"id": str(enquiry_id)}).mappings()]
    return add_names(db, rows, ("lost_by_user_id", "reopened_by_user_id")) if rows else rows


def update_enquiry_follow_up(
    db,
    enquiry_id,
    next_follow_up_at,
    remarks=None,
):
    enquiry = get_enquiry_by_id(db, enquiry_id)

    if not enquiry:
        return None, "Enquiry not found"

    if enquiry.status in CLOSED_STATUSES:
        return None, f"Cannot update follow-up for {enquiry.status} enquiry"

    query = text("""
        UPDATE sales_enquiries
        SET next_follow_up_at = :next_follow_up_at,
            remarks = COALESCE(:remarks, remarks),
            updated_at = CURRENT_TIMESTAMP
        WHERE enquiry_id = :enquiry_id
        RETURNING *
    """)

    result = db.execute(
        query,
        {
            "enquiry_id": enquiry_id,
            "next_follow_up_at": next_follow_up_at,
            "remarks": remarks.strip() if remarks else None,
        },
    )

    updated_enquiry = result.mappings().first()

    db.commit()

    return updated_enquiry, None
