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
            status,
            mobile,
            tel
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
            role,
            mobile,
            tel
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


def user_out(user) -> dict:
    """The public user shape (UserResponse)."""
    return {
        "user_id": str(user["user_id"]),
        "name": user["name"],
        "email": user["email"],
        "role": user["role"],
        "mobile": user.get("mobile"),
        "tel": user.get("tel"),
    }


def update_user_contact(db: Session, user_id: str, changes: dict, actor: dict) -> dict | None:
    """DD-014: set a user's mobile / tel. Only the changed fields are written and audited
    (user_profile_audit, old and new values). Returns None if the user does not exist."""
    import json
    from datetime import datetime, timezone
    from uuid import uuid4

    user = get_user_by_id(db=db, user_id=str(user_id))
    if user is None:
        return None
    user = dict(user)
    diff = {}
    for key in ("mobile", "tel"):
        if key in changes:
            value = changes[key] or None
            if value != user.get(key):
                diff[key] = value
    if diff:
        now = datetime.now(timezone.utc)
        sets = ", ".join(f"{key} = :{key}" for key in diff)  # keys are fixed names, never input
        db.execute(text(f"UPDATE users SET {sets}, updated_at = :now WHERE user_id = :id"),
                   {**diff, "now": now, "id": str(user["user_id"])})
        db.execute(text("""INSERT INTO user_profile_audit
            (event_id, user_id, actor_id, occurred_at, before_data, after_data)
            VALUES (:event, :user, :actor, :now, CAST(:before AS jsonb), CAST(:after AS jsonb))"""),
            {"event": str(uuid4()), "user": str(user["user_id"]), "actor": str(actor["user_id"]),
             "now": now, "before": json.dumps({k: user.get(k) for k in diff}), "after": json.dumps(diff)})
        db.commit()
        user.update(diff)
    return user
