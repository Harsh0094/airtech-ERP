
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
            assigned_to_user_id,
            assigned_to_name,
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
            :assigned_to_user_id,
            :assigned_to_name,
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
