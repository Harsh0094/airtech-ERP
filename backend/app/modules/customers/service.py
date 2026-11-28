from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session


def create_customer(
    db: Session,
    customer_data: dict,
):
    query = text("""
        INSERT INTO customers (
            customer_id,
            name,
            phone,
            email,
            address,
            contact_person,
            gst_number,
            created_at,
            updated_at
        )
        VALUES (
            :customer_id,
            :name,
            :phone,
            :email,
            :address,
            :contact_person,
            :gst_number,
            CURRENT_TIMESTAMP,
            CURRENT_TIMESTAMP
        )
        RETURNING
            customer_id,
            name,
            phone,
            email,
            address,
            contact_person,
            gst_number,
            created_at,
            updated_at
    """)

    result = db.execute(
        query,
        {
            "customer_id": str(uuid4()),
            "name": customer_data["name"],
            "phone": customer_data.get("phone"),
            "email": customer_data.get("email"),
            "address": customer_data.get("address"),
            "contact_person": customer_data.get("contact_person"),
            "gst_number": customer_data.get("gst_number"),
        },
    )

    db.commit()

    return result.mappings().first()


def get_customers(db: Session):
    query = text("""
        SELECT
            customer_id,
            name,
            phone,
            email,
            address,
            contact_person,
            gst_number,
            created_at,
            updated_at
        FROM customers
        ORDER BY created_at DESC
    """)

    result = db.execute(query)

    return result.mappings().all()


def get_customer_by_id(db: Session, customer_id: str):
    query = text("""
        SELECT
            customer_id,
            name,
            phone,
            email,
            address,
            contact_person,
            gst_number,
            created_at,
            updated_at
        FROM customers
        WHERE customer_id = :customer_id
    """)

    result = db.execute(
        query,
        {"customer_id": customer_id},
    )

    return result.mappings().first()


def update_customer(
    db: Session,
    customer_id: str,
    customer_data: dict,
):
    query = text("""
        UPDATE customers
        SET
            name = :name,
            phone = :phone,
            email = :email,
            address = :address,
            contact_person = :contact_person,
            gst_number = :gst_number,
            updated_at = CURRENT_TIMESTAMP
        WHERE customer_id = :customer_id
        RETURNING
            customer_id,
            name,
            phone,
            email,
            address,
            contact_person,
            gst_number,
            created_at,
            updated_at
    """)

    result = db.execute(
        query,
        {
            "customer_id": customer_id,
            "name": customer_data["name"],
            "phone": customer_data.get("phone"),
            "email": customer_data.get("email"),
            "address": customer_data.get("address"),
            "contact_person": customer_data.get("contact_person"),
            "gst_number": customer_data.get("gst_number"),
        },
    )

    db.commit()

    return result.mappings().first()