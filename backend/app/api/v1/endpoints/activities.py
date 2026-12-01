from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import require_roles
from app.modules.activities import service
from app.modules.activities.schemas import ActivityCancellation, ActivityComplete, ActivityCreate, ActivityReschedule

router = APIRouter(prefix="/activities", tags=["Sales Activities"])
WRITE = ("Admin", "Sales", "Sales Manager")
READ = ("Admin", "Sales", "Sales Manager", "Accounts", "SDE")  # Store roles excluded (DD-005)


@router.post("/", status_code=201)
def create(payload: ActivityCreate, db: Session = Depends(get_db), user: dict = Depends(require_roles(*WRITE))):
    return service.create_activity(db, payload, user)


@router.get("/")
def list_items(activity_type: str | None = None, status: str | None = None, enquiry_id: str | None = None,
               db: Session = Depends(get_db), user: dict = Depends(require_roles(*READ))):
    return service.list_activities(db, user, activity_type, status, enquiry_id)


@router.post("/{activity_id}/complete")
def complete(activity_id: str, payload: ActivityComplete, db: Session = Depends(get_db), user: dict = Depends(require_roles(*WRITE))):
    return service.complete_activity(db, activity_id, payload, user)


@router.post("/{activity_id}/reschedule")
def reschedule(activity_id: str, payload: ActivityReschedule, db: Session = Depends(get_db), user: dict = Depends(require_roles(*WRITE))):
    return service.reschedule_activity(db, activity_id, payload, user)


@router.post("/{activity_id}/cancel")
def cancel(activity_id: str, payload: ActivityCancellation, db: Session = Depends(get_db), user: dict = Depends(require_roles(*WRITE))):
    return service.cancel_activity(db, activity_id, payload, user)


@router.get("/{activity_id}/history")
def history(activity_id: str, db: Session = Depends(get_db), user: dict = Depends(require_roles(*READ))):
    return service.activity_history(db, activity_id, user)
