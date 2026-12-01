from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.notifications.service import notify


def run_due_reminders(db: Session, now=None):
    now = now or datetime.now(timezone.utc)
    config_row = db.execute(text("SELECT value FROM sales_configuration WHERE config_key='follow_up_reminders'")).scalar_one_or_none()
    config = config_row if isinstance(config_row, dict) else {}
    working_days = config.get("working_days", [0, 1, 2, 3, 4, 5])
    if not isinstance(working_days, list) or any(not isinstance(day, int) or day < 0 or day > 6 for day in working_days):
        working_days = [0, 1, 2, 3, 4, 5]
    if now.weekday() not in working_days:
        return {"sent": 0, "skipped_non_working_day": True}
    reminder_date = now.date()
    active_managers = [str(uid) for uid in db.execute(text("SELECT user_id FROM users WHERE role='Sales Manager' AND lower(status)='active'")).scalars()]
    sent = 0

    due_enquiries = db.execute(text("""SELECT enquiry_id,enquiry_number,assigned_to_user_id FROM sales_enquiries
        WHERE next_follow_up_at<=:now AND status NOT IN ('Lost','Won','Expired')"""), {"now": now}).mappings()
    for enquiry in due_enquiries:
        recipients = set(active_managers)
        if enquiry["assigned_to_user_id"]:
            recipients.add(str(enquiry["assigned_to_user_id"]))
        for recipient in recipients:
            claimed = db.execute(text("""INSERT INTO reminder_dispatches
                (dispatch_id,user_id,entity_type,entity_id,reminder_date,created_at)
                VALUES (:id,:user,'enquiry',:entity,:date,CURRENT_TIMESTAMP)
                ON CONFLICT(user_id,entity_type,entity_id,reminder_date) DO NOTHING RETURNING dispatch_id"""), {
                "id": str(uuid4()), "user": recipient, "entity": str(enquiry["enquiry_id"]), "date": reminder_date,
            }).scalar_one_or_none()
            if claimed:
                notify(db, recipient, "overdue_followup", "Enquiry follow-up overdue",
                       f"Follow-up for enquiry {enquiry['enquiry_number']} is overdue.", "enquiry", enquiry["enquiry_id"])
                sent += 1

    due_activities = db.execute(text("""SELECT activity_id,title,owner_id FROM sales_activities
        WHERE activity_type='Follow-up' AND status='Scheduled' AND starts_at<=:now"""), {"now": now}).mappings()
    for activity in due_activities:
        recipients = set(active_managers) | {str(activity["owner_id"])}
        for recipient in recipients:
            claimed = db.execute(text("""INSERT INTO reminder_dispatches
                (dispatch_id,user_id,entity_type,entity_id,reminder_date,created_at)
                VALUES (:id,:user,'activity',:entity,:date,CURRENT_TIMESTAMP)
                ON CONFLICT(user_id,entity_type,entity_id,reminder_date) DO NOTHING RETURNING dispatch_id"""), {
                "id": str(uuid4()), "user": recipient, "entity": str(activity["activity_id"]), "date": reminder_date,
            }).scalar_one_or_none()
            if claimed:
                notify(db, recipient, "overdue_followup", "Follow-up activity overdue",
                       f"{activity['title']} is overdue.", "activity", activity["activity_id"])
                sent += 1
    db.commit()
    return {"sent": sent, "skipped_non_working_day": False}
