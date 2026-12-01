import json
from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session


def _now():
    return datetime.now(timezone.utc)


def _get(db: Session, activity_id, lock=False):
    sql = "SELECT * FROM sales_activities WHERE activity_id=:id"
    if lock:
        sql += " FOR UPDATE"
    row = db.execute(text(sql), {"id": str(activity_id)}).mappings().first()
    if not row:
        return None
    result = dict(row)
    result["details"] = result["details"] if isinstance(result["details"], dict) else json.loads(result["details"])
    return result


def _assert_manage_access(activity, actor):
    if actor.get("role") in ("Admin", "Sales Manager"):
        return
    user_id = str(actor["user_id"])
    if str(activity["owner_id"]) != user_id and str(activity["created_by"]) != user_id:
        raise HTTPException(403, "Activity is not editable by this user")


def _assert_enquiry_access(db, enquiry_id, actor):
    enquiry = db.execute(text("""SELECT created_by_user_id,assigned_to_user_id FROM sales_enquiries
        WHERE enquiry_id=:id"""), {"id": str(enquiry_id)}).mappings().first()
    if not enquiry:
        raise HTTPException(404, "Enquiry not found")
    if actor.get("role") == "Sales" and str(actor["user_id"]) not in (
        str(enquiry["created_by_user_id"]), str(enquiry["assigned_to_user_id"])
    ):
        raise HTTPException(403, "Enquiry is not accessible to this sales employee")


def _audit(db, activity, action, actor, before=None, reason=None):
    db.execute(text("""INSERT INTO sales_activity_history
        (history_id,activity_id,action,actor_id,occurred_at,before_data,after_data,reason)
        VALUES (:hid,:id,:action,:actor,:at,CAST(:before AS JSONB),CAST(:after AS JSONB),:reason)"""), {
        "hid": str(uuid4()), "id": activity["activity_id"], "action": action,
        "actor": str(actor["user_id"]), "at": _now(),
        "before": json.dumps(before) if before is not None else None,
        "after": json.dumps(activity["details"], default=str), "reason": reason,
    })


def _check_conflict(db, actor_id, starts_at, ends_at, exclude_id=None):
    if ends_at is None:
        return
    query = """SELECT activity_id,title,starts_at,ends_at FROM sales_activities
        WHERE owner_id=:owner AND status='Scheduled' AND activity_type IN ('Meeting','Site Visit')
          AND starts_at < :end_at AND ends_at > :start_at"""
    params = {"owner": str(actor_id), "start_at": starts_at, "end_at": ends_at}
    if exclude_id:
        query += " AND activity_id<>:exclude_id"
        params["exclude_id"] = str(exclude_id)
    conflict = db.execute(text(query), params).mappings().first()
    if conflict:
        raise HTTPException(409, detail={"message": "Schedule conflicts with another activity", "conflict": dict(conflict)})


def create_activity(db: Session, payload, actor):
    _assert_enquiry_access(db, payload.enquiry_id, actor)
    if payload.activity_type in ("Meeting", "Site Visit") and payload.ends_at is None:
        raise HTTPException(422, "Meetings and Site Visits require an end time")
    _check_conflict(db, actor["user_id"], payload.starts_at, payload.ends_at)
    activity_id = str(uuid4())
    details = payload.model_dump(mode="json")
    now = _now()
    row = db.execute(text("""INSERT INTO sales_activities
        (activity_id,enquiry_id,activity_type,title,status,owner_id,created_by,starts_at,ends_at,details,created_at,updated_at)
        VALUES (:id,:eid,:kind,:title,'Scheduled',:owner,:creator,:starts,:ends,CAST(:details AS JSONB),:now,:now)
        RETURNING *"""), {
        "id": activity_id, "eid": str(payload.enquiry_id), "kind": payload.activity_type,
        "title": payload.title.strip(), "owner": str(actor["user_id"]), "creator": str(actor["user_id"]),
        "starts": payload.starts_at, "ends": payload.ends_at, "details": json.dumps(details), "now": now,
    }).mappings().first()
    result = dict(row); result["details"] = details
    _audit(db, result, "created", actor)
    db.commit()
    return result


def list_activities(db: Session, actor, activity_type=None, status=None, enquiry_id=None):
    clauses, params = [], {}
    role = actor.get("role")
    if role not in ("Admin", "Sales Manager", "SDE"):
        clauses.append("(owner_id=:uid OR created_by=:uid)")
        params["uid"] = str(actor["user_id"])
    if activity_type:
        clauses.append("activity_type=:kind"); params["kind"] = activity_type
    if status:
        clauses.append("status=:status"); params["status"] = status
    if enquiry_id:
        clauses.append("enquiry_id=:eid"); params["eid"] = str(enquiry_id)
    sql = "SELECT * FROM sales_activities"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY starts_at DESC"
    result = []
    for raw in db.execute(text(sql), params).mappings():
        item = dict(raw)
        item["details"] = item["details"] if isinstance(item["details"], dict) else json.loads(item["details"])
        result.append(item)
    return result


def _update(db, row, actor, action, before, reason=None):
    db.execute(text("""UPDATE sales_activities SET status=:status,starts_at=:starts,ends_at=:ends,
        details=CAST(:details AS JSONB),updated_at=:now WHERE activity_id=:id"""), {
        "status": row["status"], "starts": row["starts_at"], "ends": row["ends_at"],
        "details": json.dumps(row["details"], default=str), "now": _now(), "id": row["activity_id"],
    })
    _audit(db, row, action, actor, before, reason)
    db.commit()
    return row


def complete_activity(db: Session, activity_id, payload, actor):
    row = _get(db, activity_id, lock=True)
    if not row:
        raise HTTPException(404, "Activity not found")
    _assert_manage_access(row, actor)
    if row["status"] != "Scheduled":
        raise HTTPException(409, "Only scheduled activities can be completed")
    before = deepcopy(row["details"])
    row["details"].setdefault("completion_history", []).append({
        **payload.model_dump(mode="json"), "actor_id": str(actor["user_id"]), "completed_at": _now().isoformat()
    })
    row["status"] = "Completed"
    return _update(db, row, actor, "completed", before)


def reschedule_activity(db: Session, activity_id, payload, actor):
    row = _get(db, activity_id, lock=True)
    if not row:
        raise HTTPException(404, "Activity not found")
    _assert_manage_access(row, actor)
    if row["status"] != "Scheduled":
        raise HTTPException(409, "Only scheduled activities can be rescheduled")
    _check_conflict(db, row["owner_id"], payload.starts_at, payload.ends_at, activity_id)
    before = deepcopy(row["details"])
    row["details"].setdefault("schedule_history", []).append({
        "previous_starts_at": row["starts_at"].isoformat(),
        "previous_ends_at": row["ends_at"].isoformat() if row["ends_at"] else None,
        "new_starts_at": payload.starts_at.isoformat(),
        "new_ends_at": payload.ends_at.isoformat() if payload.ends_at else None,
        "reason": payload.reason, "actor_id": str(actor["user_id"]), "changed_at": _now().isoformat(),
    })
    row["starts_at"], row["ends_at"] = payload.starts_at, payload.ends_at
    return _update(db, row, actor, "rescheduled", before, payload.reason)


def cancel_activity(db: Session, activity_id, payload, actor):
    row = _get(db, activity_id, lock=True)
    if not row:
        raise HTTPException(404, "Activity not found")
    _assert_manage_access(row, actor)
    if row["status"] != "Scheduled":
        raise HTTPException(409, "Only scheduled activities can be cancelled")
    before = deepcopy(row["details"])
    row["details"].setdefault("cancellation_history", []).append({
        "reason": payload.reason, "actor_id": str(actor["user_id"]), "cancelled_at": _now().isoformat()
    })
    row["status"] = "Cancelled"
    return _update(db, row, actor, "cancelled", before, payload.reason)


def activity_history(db: Session, activity_id, actor):
    row = _get(db, activity_id)
    if not row:
        raise HTTPException(404, "Activity not found")
    if actor.get("role") not in ("Admin", "Sales Manager", "SDE") and str(row["owner_id"]) != str(actor["user_id"]) and str(row["created_by"]) != str(actor["user_id"]):
        raise HTTPException(403, "Activity is not accessible to this user")
    return [dict(item) for item in db.execute(text("""SELECT action,actor_id,occurred_at,before_data,after_data,reason
        FROM sales_activity_history WHERE activity_id=:id ORDER BY occurred_at,history_id"""), {"id": str(activity_id)}).mappings()]
