from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import require_roles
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
    return service.update_configuration(db, key, payload, user)
