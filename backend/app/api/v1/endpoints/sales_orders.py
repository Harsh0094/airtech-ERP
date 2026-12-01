from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import require_roles
from app.modules.sales_orders import service
from app.modules.sales_orders.schemas import (
    ChangeRequestCreate, ChangeRequestDecision, ChangeRequestResponse, DeliveryCreate,
    OrderProgressUpdate, PurchaseDocumentAmendment, PurchaseDocumentCreate, SorCreate, SorReview,
)

router = APIRouter(prefix="/orders", tags=["Sales Orders"])
SALES = ("Admin", "Sales", "Sales Manager")
MANAGERS = ("Admin", "Sales Manager")
STORE = ("Admin", "Order / Store", "Store Team")
READ = ("Admin", "Sales", "Sales Manager", "Order / Store", "Store Team", "Accounts", "SDE")


@router.post("/purchase-documents", status_code=201)
def register_purchase_document(payload: PurchaseDocumentCreate, db: Session = Depends(get_db), user: dict = Depends(require_roles(*SALES))):
    return service.register_purchase_document(db, payload, user)


@router.get("/purchase-documents")
def list_purchase_documents(enquiry_id: str | None = None, db: Session = Depends(get_db), user: dict = Depends(require_roles(*READ))):
    return service.list_records(db, "purchase_document", enquiry_id=enquiry_id, actor=user)


@router.post("/purchase-documents/{document_id}/amendments")
def amend_purchase_document(document_id: str, payload: PurchaseDocumentAmendment, db: Session = Depends(get_db), user: dict = Depends(require_roles(*SALES))):
    return service.amend_purchase_document(db, document_id, payload, user)


@router.post("/sor", status_code=201)
def create_sor(payload: SorCreate, db: Session = Depends(get_db), user: dict = Depends(require_roles(*SALES))):
    return service.create_sor(db, payload, user)


@router.get("/sor")
def list_sor(status: str | None = None, enquiry_id: str | None = None, db: Session = Depends(get_db), user: dict = Depends(require_roles(*READ))):
    return service.list_records(db, "sor", status, enquiry_id, user)


@router.post("/sor/{sor_id}/review")
def review_sor(sor_id: str, payload: SorReview, db: Session = Depends(get_db), user: dict = Depends(require_roles(*STORE))):
    return service.review_sor(db, sor_id, payload, user)


@router.post("/change-requests", status_code=201)
def create_change_request(payload: ChangeRequestCreate, db: Session = Depends(get_db), user: dict = Depends(require_roles(*SALES))):
    return service.create_change_request(db, payload, user)


@router.get("/change-requests")
def list_change_requests(status: str | None = None, enquiry_id: str | None = None, db: Session = Depends(get_db), user: dict = Depends(require_roles(*READ))):
    return service.list_records(db, "change_request", status, enquiry_id, user)


@router.post("/change-requests/{request_id}/decision")
def decide_change_request(request_id: str, payload: ChangeRequestDecision, db: Session = Depends(get_db), user: dict = Depends(require_roles(*MANAGERS))):
    return service.decide_change_request(db, request_id, payload, user)


@router.post("/change-requests/{request_id}/response")
def respond_to_change_request(request_id: str, payload: ChangeRequestResponse, db: Session = Depends(get_db), user: dict = Depends(require_roles(*SALES))):
    return service.respond_to_change_request(db, request_id, payload, user)


@router.post("/sor/{sor_id}/deliveries", status_code=201)
def create_delivery(sor_id: str, payload: DeliveryCreate, db: Session = Depends(get_db), user: dict = Depends(require_roles(*STORE))):
    return service.create_delivery(db, sor_id, payload, user)


@router.post("/sor/{sor_id}/progress")
def update_order_progress(sor_id: str, payload: OrderProgressUpdate, db: Session = Depends(get_db), user: dict = Depends(require_roles(*STORE))):
    return service.update_order_progress(db, sor_id, payload, user)


@router.get("/{record_id}/history")
def record_history(record_id: str, db: Session = Depends(get_db), user: dict = Depends(require_roles(*READ))):
    return service.record_history(db, record_id, user)
