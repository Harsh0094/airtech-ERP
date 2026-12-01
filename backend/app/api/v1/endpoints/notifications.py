from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import require_roles
from app.modules.notifications import service
from app.modules.notifications.schemas import NotificationPreferenceUpdate, NotificationReadUpdate

router = APIRouter(prefix="/notifications", tags=["Notifications"])
ROLES = ("Admin", "Sales", "Sales Manager", "Order / Store", "Store Team", "Accounts", "SDE")


@router.get("/")
def list_items(unread_only: bool = False, category: str | None = None, limit: int = 100,
               db: Session = Depends(get_db), user: dict = Depends(require_roles(*ROLES))):
    return service.list_notifications(db, user["user_id"], unread_only, category, limit)


@router.get("/unread-count")
def unread_count(db: Session = Depends(get_db), user: dict = Depends(require_roles(*ROLES))):
    return {"unread_count": service.unread_count(db, user["user_id"])}


@router.patch("/{notification_id}")
def update_read(notification_id: str, payload: NotificationReadUpdate, db: Session = Depends(get_db),
                user: dict = Depends(require_roles(*ROLES))):
    row = service.mark_read(db, user["user_id"], notification_id, payload.read)
    if not row:
        raise HTTPException(404, "Notification not found")
    return row


@router.get("/preferences")
def preferences(db: Session = Depends(get_db), user: dict = Depends(require_roles(*ROLES))):
    return service.preferences(db, user["user_id"])


@router.put("/preferences")
def update_preference(payload: NotificationPreferenceUpdate, db: Session = Depends(get_db),
                      user: dict = Depends(require_roles(*ROLES))):
    return service.update_preference(db, user["user_id"], payload)
