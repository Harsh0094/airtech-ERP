
import json
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.enquiries.utils import generate_enquiry_number


def create_enquiry(db: Session, enquiry_data: dict, current_user: dict):
    enquiry_id = str(uuid4())
    enquiry_number = generate_enquiry_number()

    query = text("""
        INSERT INTO sales_enquiries (
            enquiry_id,
            enquiry_number,
            customer_id,
            customer_name,
            company_name,
            contact_person,
            email,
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
            :email,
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
        "created_by_name": current_user.get("full_name"),
    }

    result = db.execute(query, values)
    new_enquiry = result.mappings().first()

    db.commit()

    return new_enquiry


def get_enquiries(db: Session):
    query = text("""
        SELECT *
        FROM sales_enquiries
        ORDER BY created_at DESC
    """)

    result = db.execute(query)

    return result.mappings().all()


def get_enquiry_by_id(db: Session, enquiry_id: str):
    query = text("""
        SELECT *
        FROM sales_enquiries
        WHERE enquiry_id = :enquiry_id
    """)

    result = db.execute(
        query,
        {"enquiry_id": enquiry_id},
    )

    return result.mappings().first()


def update_enquiry(db: Session, enquiry_id: str, enquiry_data: dict):
    # Fields allowed to be updated through the general PUT endpoint.
    # Assignment fields are intentionally excluded.
    allowed_fields = {
        "customer_id",
        "customer_name",
        "company_name",
        "contact_person",
        "email",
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


def assign_enquiry(db, enquiry_id, assigned_to_user_id):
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


def update_enquiry_status(db, enquiry_id, new_status):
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

    query = text("""
        UPDATE sales_enquiries
        SET status = :new_status,
            updated_at = CURRENT_TIMESTAMP
        WHERE enquiry_id = :enquiry_id
        RETURNING *
    """)

    result = db.execute(
        query,
        {
            "new_status": new_status,
            "enquiry_id": enquiry_id,
        },
    )

    updated_enquiry = result.mappings().first()

    db.commit()

    return updated_enquiry, None


def mark_enquiry_lost(
    db,
    enquiry_id,
    lost_reason,
    lost_reason_details,
    remarks,
    current_user,
):
    enquiry = get_enquiry_by_id(db, enquiry_id)

    if not enquiry:
        return None, "Enquiry not found"

    if enquiry.status in CLOSED_STATUSES:
        return None, f"{enquiry.status} enquiry is already closed"

    # Validate Lost Reason
    allowed_lost_reasons = {
        "Price Too High",
        "Competitor Selected",
        "Customer Cancelled Requirement",
        "Budget Not Available",
        "Requirement Postponed",
        "Technical Mismatch",
        "Customer Not Responding",
        "Delivery Timeline Issue",
        "Duplicate Enquiry",
        "Other",
    }

    if lost_reason not in allowed_lost_reasons:
        return None, "Invalid Lost Reason"

    # Require specific details for every Lost enquiry
    if not lost_reason_details or not lost_reason_details.strip():
        return None, "Lost reason details are mandatory"

    # Validate minimum 150 words
    word_count = len(remarks.split())

    if word_count < 150:
        return (
            None,
            f"Lost remark must contain at least 150 words. "
            f"Current word count: {word_count}",
        )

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

    db.commit()

    return updated_enquiry, None


def reopen_enquiry(
    db,
    enquiry_id,
    reopen_note,
    current_user,
):
    enquiry = get_enquiry_by_id(db, enquiry_id)

    if not enquiry:
        return None, "Enquiry not found"

    if enquiry.status != "Lost":
        return None, "Only Lost enquiries can be reopened"

    if not reopen_note or not reopen_note.strip():
        return None, "Reopening note is mandatory"

    query = text("""
        UPDATE sales_enquiries
        SET status = 'New',
            reopen_note = :reopen_note,
            reopened_at = CURRENT_TIMESTAMP,
            reopened_by_user_id = :reopened_by_user_id,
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
        },
    )

    reopened_enquiry = result.mappings().first()

    db.commit()

    return reopened_enquiry, None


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
