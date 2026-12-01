from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session


MANDATORY_CATEGORIES = {"assignment", "sor_review", "change_request", "delivery", "quotation_approval", "overdue_followup"}


def notify(db: Session, user_id, category, title, message, entity_type, entity_id):
    enabled = db.execute(text("""SELECT enabled FROM notification_preferences
        WHERE user_id=:uid AND category=:category"""), {
        "uid": str(user_id), "category": category,
    }).scalar_one_or_none()
    if category not in MANDATORY_CATEGORIES and enabled is False:
        return None
    notification_id = str(uuid4())
    db.execute(text("""INSERT INTO sales_notifications
        (notification_id,user_id,category,title,message,entity_type,entity_id,created_at)
        VALUES (:id,:uid,:category,:title,:message,:entity_type,:entity_id,CURRENT_TIMESTAMP)"""), {
        "id": notification_id, "uid": str(user_id), "category": category,
        "title": title, "message": message, "entity_type": entity_type,
        "entity_id": str(entity_id),
    })
    return notification_id


def list_notifications(db: Session, user_id, unread_only=False, category=None, limit=100):
    clauses = ["user_id=:uid"]
    params = {"uid": str(user_id), "limit": max(1, min(limit, 200))}
    if unread_only:
        clauses.append("read_at IS NULL")
    if category:
        clauses.append("category=:category"); params["category"] = category
    return [dict(row) for row in db.execute(text("""SELECT * FROM sales_notifications WHERE """
        + " AND ".join(clauses) + " ORDER BY created_at DESC LIMIT :limit"), params).mappings()]


def unread_count(db: Session, user_id):
    return db.execute(text("SELECT count(*) FROM sales_notifications WHERE user_id=:uid AND read_at IS NULL"),
                      {"uid": str(user_id)}).scalar_one()


def mark_read(db: Session, user_id, notification_id, read):
    row = db.execute(text("""UPDATE sales_notifications SET read_at=
        CASE WHEN :read THEN COALESCE(read_at,CURRENT_TIMESTAMP) ELSE NULL END
        WHERE notification_id=:id AND user_id=:uid RETURNING *"""), {
        "read": read, "id": str(notification_id), "uid": str(user_id),
    }).mappings().first()
    if row:
        db.commit()
    return dict(row) if row else None


def preferences(db: Session, user_id):
    current = {row["category"]: row["enabled"] for row in db.execute(text(
        "SELECT category,enabled FROM notification_preferences WHERE user_id=:uid"), {"uid": str(user_id)}).mappings()}
    return [{"category": category, "enabled": current.get(category, True), "mandatory": category in MANDATORY_CATEGORIES}
            for category in sorted(set(current) | MANDATORY_CATEGORIES)]


def update_preference(db: Session, user_id, payload):
    if payload.category in MANDATORY_CATEGORIES and not payload.enabled:
        from fastapi import HTTPException
        raise HTTPException(400, "This notification category is mandatory")
    db.execute(text("""INSERT INTO notification_preferences(user_id,category,enabled,updated_at)
        VALUES (:uid,:category,:enabled,CURRENT_TIMESTAMP)
        ON CONFLICT (user_id,category) DO UPDATE SET enabled=:enabled,updated_at=CURRENT_TIMESTAMP"""), {
        "uid": str(user_id), "category": payload.category, "enabled": payload.enabled,
    })
    db.commit()
    return {"category": payload.category, "enabled": payload.enabled, "mandatory": False}
