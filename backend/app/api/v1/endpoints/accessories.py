"""DD-015: accessory master, compatibility and standard sets.

Every write is Store Manager / Admin only (as the product master, DD-010). The quotation
roles may read a model's compatibility, standard set and quote options (Phase 6c).
"""
from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.accessories import service
from app.modules.accessories.schemas import (
    AccessoryCreate,
    AccessoryImportResult,
    AccessoryPage,
    AccessoryType,
    AccessoryUpdate,
    CompatibilityResponse,
    CompatibilityUpdate,
    LinkImportResult,
    MasterHistoryEntry,
    QuoteOptions,
    StandardSetResponse,
    StandardSetUpdate,
)
from app.modules.auth.dependencies import require_roles
from app.modules.products.schemas import ProductResponse

router = APIRouter(tags=["Accessories"])

MANAGERS = ("Admin", "Store Manager")
PICKERS = MANAGERS + ("Sales", "Sales Manager", "SDE")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _xlsx(data, name):
    return Response(data, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---- Accessories (static paths before /{accessory_id}) -------------------------------

@router.get("/accessories", response_model=AccessoryPage)
def list_accessories(
    q: str | None = Query(default=None, max_length=100),
    accessory_type: AccessoryType | None = None,
    active: bool | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*MANAGERS)),
):
    return service.list_accessories(db, q, accessory_type, active, page, page_size)


@router.get("/accessories/export")
def export_accessories(db: Session = Depends(get_db), user: dict = Depends(require_roles(*MANAGERS))):
    return _xlsx(service.export_accessories(db), "accessories.xlsx")


@router.post("/accessories/import", response_model=AccessoryImportResult)
async def import_accessories(
    file: UploadFile = File(...),
    dry_run: bool = Query(default=True),
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*MANAGERS)),
):
    return service.import_accessories(db, await file.read(service.products.MAX_IMPORT_BYTES + 1), dry_run, user)


@router.get("/accessories/compatibility/export")
def export_compatibility(db: Session = Depends(get_db), user: dict = Depends(require_roles(*MANAGERS))):
    return _xlsx(service.export_compatibility(db), "compatibility.xlsx")


@router.post("/accessories/compatibility/import", response_model=LinkImportResult)
async def import_compatibility(
    file: UploadFile = File(...),
    dry_run: bool = Query(default=True),
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*MANAGERS)),
):
    return service.import_compatibility(db, await file.read(service.products.MAX_IMPORT_BYTES + 1), dry_run, user)


@router.post("/accessories", response_model=ProductResponse, status_code=201)
def create_accessory(payload: AccessoryCreate, db: Session = Depends(get_db),
                     user: dict = Depends(require_roles(*MANAGERS))):
    return service.create_accessory(db, payload.model_dump(), user)


@router.get("/accessories/{accessory_id}", response_model=ProductResponse)
def get_accessory(accessory_id: str, db: Session = Depends(get_db),
                  user: dict = Depends(require_roles(*MANAGERS))):
    return service.get_accessory(db, accessory_id)


@router.patch("/accessories/{accessory_id}", response_model=ProductResponse)
def update_accessory(accessory_id: str, payload: AccessoryUpdate, db: Session = Depends(get_db),
                     user: dict = Depends(require_roles(*MANAGERS))):
    return service.update_accessory(db, accessory_id, payload.model_dump(exclude_unset=True), user)


@router.post("/accessories/{accessory_id}/deactivate", response_model=ProductResponse)
def deactivate_accessory(accessory_id: str, db: Session = Depends(get_db),
                         user: dict = Depends(require_roles(*MANAGERS))):
    return service.set_accessory_active(db, accessory_id, False, user)


@router.post("/accessories/{accessory_id}/activate", response_model=ProductResponse)
def activate_accessory(accessory_id: str, db: Session = Depends(get_db),
                       user: dict = Depends(require_roles(*MANAGERS))):
    return service.set_accessory_active(db, accessory_id, True, user)


@router.get("/accessories/{accessory_id}/history")
def accessory_history(accessory_id: str, db: Session = Depends(get_db),
                      user: dict = Depends(require_roles(*MANAGERS))):
    return service.accessory_history(db, accessory_id)


# ---- Per model -----------------------------------------------------------------------

@router.get("/products/{product_id}/compatibility", response_model=CompatibilityResponse)
def get_compatibility(product_id: str, db: Session = Depends(get_db),
                      user: dict = Depends(require_roles(*PICKERS))):
    return service.get_compatibility(db, product_id)


@router.put("/products/{product_id}/compatibility", response_model=CompatibilityResponse)
def put_compatibility(product_id: str, payload: CompatibilityUpdate, db: Session = Depends(get_db),
                      user: dict = Depends(require_roles(*MANAGERS))):
    return service.put_compatibility(db, product_id, payload.accessory_ids, user)


@router.get("/products/{product_id}/standard-set", response_model=StandardSetResponse)
def get_standard_set(product_id: str, db: Session = Depends(get_db),
                     user: dict = Depends(require_roles(*PICKERS))):
    return service.get_standard_set(db, product_id)


@router.put("/products/{product_id}/standard-set", response_model=StandardSetResponse)
def put_standard_set(product_id: str, payload: StandardSetUpdate, db: Session = Depends(get_db),
                     user: dict = Depends(require_roles(*MANAGERS))):
    return service.put_standard_set(db, product_id, [s.model_dump() for s in payload.slots], user)


@router.get("/products/{product_id}/accessory-history", response_model=list[MasterHistoryEntry])
def model_accessory_history(product_id: str, db: Session = Depends(get_db),
                            user: dict = Depends(require_roles(*MANAGERS))):
    return service.model_history(db, product_id)


@router.get("/products/{product_id}/quote-options", response_model=QuoteOptions)
def quote_options(product_id: str, db: Session = Depends(get_db),
                  user: dict = Depends(require_roles(*PICKERS))):
    return service.quote_options(db, product_id)
