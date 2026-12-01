from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session


def get_user_by_email(
    db: Session,
    email: str,
):
    query = text("""
        SELECT
            user_id,
            name,
            email,
            role,
            password_hash,
            status
        FROM users
        WHERE email = :email
        LIMIT 1
    """)

    result = db.execute(
        query,
        {"email": email},
    )

    user = result.mappings().first()

    return user


def register_user(
    db: Session,
    name: str,
    email: str,
    password_hash: str,
    role: str = "Sales",
):
    # Check whether the email already exists
    existing_user = get_user_by_email(
        db,
        email,
    )

    if existing_user is not None:
        return None

    query = text("""
        INSERT INTO users (
            user_id,
            name,
            email,
            role,
            password_hash,
            status,
            created_at,
            updated_at
        )
        VALUES (
            :user_id,
            :name,
            :email,
            :role,
            :password_hash,
            :status,
            CURRENT_TIMESTAMP,
            CURRENT_TIMESTAMP
        )
        RETURNING
            user_id,
            name,
            email,
            role,
            status
    """)

    result = db.execute(
        query,
        {
            "user_id": str(uuid4()),
            "name": name,
            "email": email,
            "role": role,
            "password_hash": password_hash,
            "status": "Active",
        },
    )

    db.commit()

    return result.mappings().first()


def get_user_by_id(
    db: Session,
    user_id: str,
):
    query = text("""
        SELECT
            user_id,
            name,
            email,
            role,
            status
        FROM users
        WHERE user_id = :user_id
        LIMIT 1
    """)

    result = db.execute(
        query,
        {"user_id": user_id},
    )

    return result.mappings().first()


def list_users(
    db: Session,
    role: str | None = None,
):
    """Active users, optionally filtered by role, for assignment pickers."""
    query = text("""
        SELECT
            user_id,
            name,
            email,
            role
        FROM users
        WHERE LOWER(status) = 'active'
          AND (CAST(:role AS TEXT) IS NULL OR role = :role)
        ORDER BY name
    """)

    result = db.execute(
        query,
        {"role": role},
    )

    return [dict(row) for row in result.mappings().all()]
