"""DD-015: kits (bill of materials). Managed by Store Manager / Admin. The quotation roles
may expand an active kit into quotation lines (Phase 6c)."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.accessories import service
from app.modules.accessories.schemas import (
    KitCreate,
    KitExpandRequest,
    KitExpansion,
    KitResponse,
    KitUpdate,
    MasterHistoryEntry,
)
from app.modules.auth.dependencies import require_roles

router = APIRouter(prefix="/kits", tags=["Kits"])

MANAGERS = ("Admin", "Store Manager")
PICKERS = MANAGERS + ("Sales", "Sales Manager", "SDE")


@router.get("", response_model=list[KitResponse])
def list_kits(active: bool | None = None, db: Session = Depends(get_db),
              user: dict = Depends(require_roles(*MANAGERS))):
    return service.list_kits(db, active)


@router.post("", response_model=KitResponse, status_code=201)
def create_kit(payload: KitCreate, db: Session = Depends(get_db), user: dict = Depends(require_roles(*MANAGERS))):
    return service.create_kit(db, payload.model_dump(), user)


@router.get("/{kit_id}", response_model=KitResponse)
def get_kit(kit_id: str, db: Session = Depends(get_db), user: dict = Depends(require_roles(*MANAGERS))):
    return service.get_kit(db, kit_id)


@router.patch("/{kit_id}", response_model=KitResponse)
def update_kit(kit_id: str, payload: KitUpdate, db: Session = Depends(get_db),
               user: dict = Depends(require_roles(*MANAGERS))):
    data = payload.model_dump(exclude_unset=True)
    if data.get("items") is not None:
        data["items"] = [dict(i) for i in data["items"]]
    return service.update_kit(db, kit_id, data, user)


@router.post("/{kit_id}/deactivate", response_model=KitResponse)
def deactivate_kit(kit_id: str, db: Session = Depends(get_db), user: dict = Depends(require_roles(*MANAGERS))):
    return service.set_kit_active(db, kit_id, False, user)


@router.post("/{kit_id}/activate", response_model=KitResponse)
def activate_kit(kit_id: str, db: Session = Depends(get_db), user: dict = Depends(require_roles(*MANAGERS))):
    return service.set_kit_active(db, kit_id, True, user)


@router.get("/{kit_id}/history", response_model=list[MasterHistoryEntry])
def kit_history(kit_id: str, db: Session = Depends(get_db), user: dict = Depends(require_roles(*MANAGERS))):
    return service.kit_history(db, kit_id)


@router.post("/{kit_id}/expand", response_model=KitExpansion)
def expand_kit(kit_id: str, payload: KitExpandRequest, db: Session = Depends(get_db),
               user: dict = Depends(require_roles(*PICKERS))):
    return service.expand_kit(db, kit_id, payload.units, payload.link_key)
