from datetime import datetime

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import require_roles
from app.modules.reports import service

router = APIRouter(prefix="/reports", tags=["Sales Reports"])
READ = ("Admin", "Sales", "Sales Manager", "SDE")
MANAGERS = ("Admin", "Sales Manager", "SDE")


@router.get("/pipeline")
def pipeline(date_from: datetime | None = None, date_to: datetime | None = None,
             employee_id: str | None = None, customer: str | None = None, status: str | None = None,
             db: Session = Depends(get_db), user: dict = Depends(require_roles(*READ))):
    return service.pipeline(db, user, date_from, date_to, employee_id, customer, status)


@router.get("/pipeline.csv")
def pipeline_csv(date_from: datetime | None = None, date_to: datetime | None = None,
                 employee_id: str | None = None, customer: str | None = None, status: str | None = None,
                 db: Session = Depends(get_db), user: dict = Depends(require_roles(*READ))):
    result = service.pipeline(db, user, date_from, date_to, employee_id, customer, status)
    service.audit_export(db, user, "sales-pipeline", {
        "date_from": date_from, "date_to": date_to, "employee_id": employee_id,
        "customer": customer, "status": status,
    })
    return Response(service.to_csv(result), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=sales-pipeline.csv"})


@router.get("/pipeline.xlsx")
def pipeline_xlsx(date_from: datetime | None = None, date_to: datetime | None = None,
                  employee_id: str | None = None, customer: str | None = None, status: str | None = None,
                  db: Session = Depends(get_db), user: dict = Depends(require_roles(*READ))):
    filters = {"date_from": date_from, "date_to": date_to, "employee_id": employee_id, "customer": customer, "status": status}
    result = service.pipeline(db, user, date_from, date_to, employee_id, customer, status)
    service.audit_export(db, user, "sales-pipeline-xlsx", filters)
    return Response(service.to_xlsx(result), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": "attachment; filename=sales-pipeline.xlsx"})


@router.get("/pipeline.pdf")
def pipeline_pdf(date_from: datetime | None = None, date_to: datetime | None = None,
                 employee_id: str | None = None, customer: str | None = None, status: str | None = None,
                 db: Session = Depends(get_db), user: dict = Depends(require_roles(*READ))):
    filters = {"date_from": date_from, "date_to": date_to, "employee_id": employee_id, "customer": customer, "status": status}
    result = service.pipeline(db, user, date_from, date_to, employee_id, customer, status)
    service.audit_export(db, user, "sales-pipeline-pdf", filters)
    return Response(service.to_pdf(result, "Sales Pipeline Report"), media_type="application/pdf",
                    headers={"Content-Disposition": "attachment; filename=sales-pipeline.pdf"})


@router.get("/lost-reasons")
def lost_reasons(date_from: datetime | None = None, date_to: datetime | None = None,
                 employee_id: str | None = None, customer: str | None = None,
                 db: Session = Depends(get_db), user: dict = Depends(require_roles(*READ))):
    return service.lost_reasons(db, user, date_from, date_to, employee_id, customer)


@router.get("/lost-reasons.xlsx")
def lost_reasons_xlsx(date_from: datetime | None = None, date_to: datetime | None = None,
                      employee_id: str | None = None, customer: str | None = None,
                      db: Session = Depends(get_db), user: dict = Depends(require_roles(*READ))):
    filters = {"date_from": date_from, "date_to": date_to, "employee_id": employee_id, "customer": customer}
    result = service.lost_reasons(db, user, date_from, date_to, employee_id, customer)
    service.audit_export(db, user, "lost-reasons-xlsx", filters)
    return Response(service.to_xlsx(result), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": "attachment; filename=lost-reasons.xlsx"})


@router.get("/lost-reasons.pdf")
def lost_reasons_pdf(date_from: datetime | None = None, date_to: datetime | None = None,
                     employee_id: str | None = None, customer: str | None = None,
                     db: Session = Depends(get_db), user: dict = Depends(require_roles(*READ))):
    filters = {"date_from": date_from, "date_to": date_to, "employee_id": employee_id, "customer": customer}
    result = service.lost_reasons(db, user, date_from, date_to, employee_id, customer)
    service.audit_export(db, user, "lost-reasons-pdf", filters)
    return Response(service.to_pdf(result, "Lost Enquiry Reasons"), media_type="application/pdf",
                    headers={"Content-Disposition": "attachment; filename=lost-reasons.pdf"})


@router.get("/workload")
def workload(db: Session = Depends(get_db), user: dict = Depends(require_roles(*MANAGERS))):
    return service.workload(db, user)
