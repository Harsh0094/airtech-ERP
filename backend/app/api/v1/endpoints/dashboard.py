from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import require_roles
from app.modules.dashboard.service import summary

router = APIRouter(prefix="/dashboard", tags=["Dashboards"])
ROLES = ("Admin", "Sales", "Sales Manager", "Order / Store", "Store Team", "Accounts", "SDE")


@router.get("/summary")
def get_summary(db: Session = Depends(get_db), user: dict = Depends(require_roles(*ROLES))):
    return summary(db, user)
