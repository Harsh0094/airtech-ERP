import csv
import io
import json
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session


def _filters(actor, date_from=None, date_to=None, employee_id=None, customer=None, status=None):
    clauses, params = [], {}
    role = actor.get("role")
    if role == "Sales":
        clauses.append("(e.created_by_user_id=:actor_id OR e.assigned_to_user_id=:actor_id)")
        params["actor_id"] = str(actor["user_id"])
        if employee_id and str(actor["user_id"]) != str(employee_id):
            raise HTTPException(403, "Sales employees can only report on their own accessible enquiries")
    elif employee_id:
        clauses.append("e.assigned_to_user_id=:employee_id"); params["employee_id"] = str(employee_id)
    if date_from:
        clauses.append("e.created_at>=:date_from"); params["date_from"] = date_from
    if date_to:
        clauses.append("e.created_at<:date_to"); params["date_to"] = date_to
    if customer:
        clauses.append("(e.customer_name ILIKE :customer OR e.company_name ILIKE :customer)")
        params["customer"] = f"%{customer}%"
    if status:
        clauses.append("e.status=:status"); params["status"] = status
    return (" AND ".join(clauses) if clauses else "TRUE"), params


def pipeline(db: Session, actor, date_from=None, date_to=None, employee_id=None, customer=None, status=None):
    where, params = _filters(actor, date_from, date_to, employee_id, customer, status)
    return [dict(row) for row in db.execute(text("""SELECT e.status,e.enquiry_category,COUNT(*) AS enquiry_count,
        COALESCE(SUM(q.amount),0) AS quotation_value
        FROM sales_enquiries e
        LEFT JOIN LATERAL (SELECT MAX(total_amount) AS amount FROM quotations WHERE enquiry_id=e.enquiry_id) q ON TRUE
        WHERE """ + where + " GROUP BY e.status,e.enquiry_category ORDER BY e.status,e.enquiry_category"), params).mappings()]


def lost_reasons(db: Session, actor, date_from=None, date_to=None, employee_id=None, customer=None):
    where, params = _filters(actor, date_from, date_to, employee_id, customer, "Lost")
    return [dict(row) for row in db.execute(text("""SELECT e.lost_reason,COUNT(*) AS lost_count,
        COALESCE(SUM(q.amount),0) AS quotation_value
        FROM sales_enquiries e
        LEFT JOIN LATERAL (SELECT MAX(total_amount) AS amount FROM quotations WHERE enquiry_id=e.enquiry_id) q ON TRUE
        WHERE """ + where + " GROUP BY e.lost_reason ORDER BY lost_count DESC"), params).mappings()]


def workload(db: Session, actor):
    where = ""
    params = {}
    if actor.get("role") == "Sales":
        where = "AND u.user_id=:uid"; params["uid"] = str(actor["user_id"])
    return [dict(row) for row in db.execute(text("""SELECT u.user_id,u.name,
        COUNT(DISTINCT e.enquiry_id) FILTER (WHERE e.status NOT IN ('Lost','Won','Expired')) AS active_enquiries,
        COUNT(DISTINCT e.enquiry_id) FILTER (WHERE e.next_follow_up_at<CURRENT_TIMESTAMP AND e.status NOT IN ('Lost','Won','Expired')) AS overdue_follow_ups,
        COUNT(DISTINCT q.quotation_id) FILTER (WHERE q.status='Pending Approval' AND q.approval_status='Pending') AS pending_quotations,
        COUNT(DISTINCT q.quotation_id) FILTER (WHERE q.status='Pending Approval'
            AND q.approval_status IN ('Approved','Not Required')) AS approved_not_sent
        FROM users u LEFT JOIN sales_enquiries e ON e.assigned_to_user_id=u.user_id
        LEFT JOIN quotations q ON q.enquiry_id=e.enquiry_id
        WHERE u.role='Sales' AND lower(u.status)='active' """ + where + " GROUP BY u.user_id,u.name ORDER BY u.name"), params).mappings()]


def to_csv(rows):
    if not rows:
        return ""
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def audit_export(db: Session, actor, report_name, filters):
    db.execute(text("""INSERT INTO sales_report_exports
        (export_id,report_name,actor_id,filters,exported_at)
        VALUES (:id,:report,:actor,CAST(:filters AS JSONB),CURRENT_TIMESTAMP)"""), {
        "id": str(uuid4()), "report": report_name, "actor": str(actor["user_id"]),
        "filters": json.dumps(filters, default=str),
    })
    db.commit()


def to_xlsx(rows):
    from openpyxl import Workbook
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Report")
    if rows:
        fields = list(rows[0].keys())
        sheet.append(fields)
        for row in rows:
            sheet.append([str(row.get(field) if row.get(field) is not None else "") for field in fields])
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def to_pdf(rows, title):
    from html import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    output = io.BytesIO()
    doc = SimpleDocTemplate(output, pagesize=landscape(letter), rightMargin=0.45*inch,
                            leftMargin=0.45*inch, topMargin=0.5*inch, bottomMargin=0.5*inch)
    styles = getSampleStyleSheet()
    content = [Paragraph(escape(title), styles["Title"]), Spacer(1, 0.2*inch)]
    if rows:
        fields = list(rows[0].keys())
        matrix = [[Paragraph(escape(str(field)), styles["BodyText"]) for field in fields]]
        for row in rows:
            matrix.append([Paragraph(escape(str(row.get(field) if row.get(field) is not None else "")), styles["BodyText"]) for field in fields])
        table = Table(matrix, repeatRows=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#183B56")),
            ("TEXTCOLOR", (0,0), (-1,0), colors.white),
            ("GRID", (0,0), (-1,-1), 0.35, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0,0), (-1,-1), "TOP"),
            ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#F1F5F9")]),
            ("FONTSIZE", (0,0), (-1,-1), 7),
            ("LEFTPADDING", (0,0), (-1,-1), 5),
            ("RIGHTPADDING", (0,0), (-1,-1), 5),
        ]))
        content.append(table)
    else:
        content.append(Paragraph("No records matched the selected filters.", styles["BodyText"]))
    doc.build(content)
    return output.getvalue()
