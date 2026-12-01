from sqlalchemy import text
from sqlalchemy.orm import Session


def _scope(actor):
    if actor.get("role") in ("Admin", "Sales Manager", "SDE"):
        return "", {}
    return " AND (e.created_by_user_id=:uid OR e.assigned_to_user_id=:uid)", {"uid": str(actor["user_id"])}


def summary(db: Session, actor):
    if actor.get("role") in ("Order / Store", "Store Team"):
        pending_sor = db.execute(text("""SELECT COUNT(*) FROM sales_order_records
            WHERE record_type='sor' AND status='Pending Review'""")).scalar_one()
        return {"sor_review_queue": pending_sor}
    scope, params = _scope(actor)
    enquiry_statuses = [dict(row) for row in db.execute(text("""SELECT e.status,COUNT(*) AS count
        FROM sales_enquiries e WHERE TRUE""" + scope + " GROUP BY e.status ORDER BY e.status"), params).mappings()]
    overdue = db.execute(text("""SELECT COUNT(*) FROM sales_enquiries e
        WHERE e.next_follow_up_at < CURRENT_TIMESTAMP AND e.status NOT IN ('Lost','Won')""" + scope), params).scalar_one()
    pending_quotes = db.execute(text("""SELECT COUNT(*) FROM quotations q JOIN sales_enquiries e USING (enquiry_id)
        WHERE q.status='Pending Approval' AND q.approval_status='Pending'""" + scope), params).scalar_one()
    pending_changes = db.execute(text("""SELECT COUNT(*) FROM sales_order_records r
        JOIN sales_enquiries e ON e.enquiry_id=(r.payload->>'enquiry_id')::uuid
        WHERE r.record_type='change_request' AND r.status='Pending Manager Review'""" + scope), params).scalar_one()
    pending_sor = db.execute(text("""SELECT COUNT(*) FROM sales_order_records r
        JOIN sales_enquiries e ON e.enquiry_id=(r.payload->>'enquiry_id')::uuid
        WHERE r.record_type='sor' AND r.status='Pending Review'""" + scope), params).scalar_one()
    overdue_activities = db.execute(text("""SELECT COUNT(*) FROM sales_activities a
        JOIN sales_enquiries e ON e.enquiry_id=a.enquiry_id
        WHERE a.activity_type='Follow-up' AND a.status='Scheduled' AND a.starts_at < CURRENT_TIMESTAMP""" + scope), params).scalar_one()
    return {
        "enquiries_by_status": enquiry_statuses,
        "overdue_enquiries": overdue,
        "pending_quotation_approvals": pending_quotes,
        "pending_change_requests": pending_changes,
        "sor_review_queue": pending_sor,
        "overdue_follow_ups": overdue_activities,
    }
