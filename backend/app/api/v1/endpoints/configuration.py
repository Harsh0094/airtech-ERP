from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import require_roles
from app.modules.activities import outcomes
from app.modules.configuration import service
from app.modules.configuration.schemas import ConfigurationUpdate

router = APIRouter(prefix="/admin/configuration", tags=["Sales Configuration"])


@router.get("/")
def list_items(db: Session = Depends(get_db), user: dict = Depends(require_roles("Admin"))):
    return service.list_configuration(db)


@router.get("/{key}/history")
def history(key: str, db: Session = Depends(get_db), user: dict = Depends(require_roles("Admin"))):
    return service.configuration_history(db, key)


@router.put("/{key}")
def update(key: str, payload: ConfigurationUpdate, db: Session = Depends(get_db), user: dict = Depends(require_roles("Admin"))):
    if not key or len(key) > 120:
        raise HTTPException(422, "Configuration key must be 1 to 120 characters")
    if key == outcomes.OUTCOMES_KEY:
        problems = outcomes.validate_outcomes_config(payload.value)
        if problems:
            raise HTTPException(422, "Invalid follow-up outcomes: " + "; ".join(problems))
    if key == outcomes.QUOTATION_FOLLOW_UP_KEY and (
            not isinstance(payload.value, int) or isinstance(payload.value, bool) or not 0 <= payload.value <= 60):
        raise HTTPException(422, "quotation_follow_up_days must be a whole number from 0 to 60")
    return service.update_configuration(db, key, payload, user)
