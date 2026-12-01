import json
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session


def list_configuration(db: Session):
    return [dict(row) for row in db.execute(text("""SELECT config_key,value,effective_at,updated_by,updated_at
        FROM sales_configuration ORDER BY config_key""")).mappings()]


def get_configuration(db: Session, key: str):
    row = db.execute(text("SELECT * FROM sales_configuration WHERE config_key=:key"), {"key": key}).mappings().first()
    return dict(row) if row else None


def get_config_value(db: Session, key: str, default=None, now=None):
    """Return the stored value for `key`, or `default` when the key is missing or not yet effective."""
    row = db.execute(text("SELECT value,effective_at FROM sales_configuration WHERE config_key=:key"),
                     {"key": key}).mappings().first()
    if not row:
        return default
    effective_at = row.get("effective_at")
    if effective_at is not None and effective_at > (now or datetime.now(timezone.utc)):
        return default
    value = row.get("value")
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return default
    return default if value is None else value


def update_configuration(db: Session, key: str, payload, actor):
    old = get_configuration(db, key)
    value = payload.value
    db.execute(text("""INSERT INTO sales_configuration(config_key,value,effective_at,updated_by,updated_at)
        VALUES (:key,CAST(:value AS JSONB),:effective,:actor,CURRENT_TIMESTAMP)
        ON CONFLICT(config_key) DO UPDATE SET value=CAST(:value AS JSONB),effective_at=:effective,
            updated_by=:actor,updated_at=CURRENT_TIMESTAMP"""), {
        "key": key, "value": json.dumps(value, default=str), "effective": payload.effective_at,
        "actor": str(actor["user_id"]),
    })
    db.execute(text("""INSERT INTO sales_configuration_audit
        (event_id,config_key,actor_id,occurred_at,before_data,after_data,reason)
        VALUES (:id,:key,:actor,CURRENT_TIMESTAMP,CAST(:before AS JSONB),CAST(:after AS JSONB),:reason)"""), {
        "id": str(uuid4()), "key": key, "actor": str(actor["user_id"]),
        "before": json.dumps(old, default=str) if old else None,
        "after": json.dumps({"value": value, "effective_at": payload.effective_at}, default=str),
        "reason": payload.reason,
    })
    db.commit()
    return get_configuration(db, key)


def configuration_history(db: Session, key: str):
    return [dict(row) for row in db.execute(text("""SELECT actor_id,occurred_at,before_data,after_data,reason
        FROM sales_configuration_audit WHERE config_key=:key ORDER BY occurred_at,event_id"""),
        {"key": key}).mappings()]
