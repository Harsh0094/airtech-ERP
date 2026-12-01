from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import require_roles
from app.modules.activities import outcomes, service
from app.modules.activities.schemas import ActivityCancellation, ActivityComplete, ActivityCreate, ActivityReschedule

router = APIRouter(prefix="/activities", tags=["Sales Activities"])
WRITE = ("Admin", "Sales", "Sales Manager")
READ = ("Admin", "Sales", "Sales Manager", "Accounts", "SDE")  # Store roles excluded (DD-005)


@router.post("/", status_code=201)
def create(payload: ActivityCreate, db: Session = Depends(get_db), user: dict = Depends(require_roles(*WRITE))):
    return service.create_activity(db, payload, user)


@router.get("/follow-up-outcomes")
def follow_up_outcomes(db: Session = Depends(get_db), user: dict = Depends(require_roles(*READ))):
    """Configured follow-up outcomes with the suggested next follow-up time for each (DD-006)."""
    return outcomes.list_outcomes(db)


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
