from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import require_roles
from app.modules.products import service
from app.modules.products.schemas import (
    CategoryResponse,
    CategoryUpdate,
    ImportResult,
    ProductCreate,
    ProductPage,
    ProductResponse,
    ProductUpdate,
)

router = APIRouter(prefix="/products", tags=["Products"])

# DD-010: the product master is managed only by Store Manager and Admin.
# Sales and every other role get 403 on every route here, except /search and
# /categories, which the quotation roles use to pick products (Phase 2).
MANAGERS = ("Admin", "Store Manager")
# Phase 2: the quotation roles may search and pick products (read-only).
QUOTE = ("Admin", "Sales", "Sales Manager", "SDE")
PICKERS = MANAGERS + QUOTE[1:]


@router.get("", response_model=ProductPage)
def list_products(
    q: str | None = Query(default=None, max_length=100),
    category_id: str | None = None,
    active: bool | None = None,
    price_missing: bool | None = None,
    accessories: bool | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*MANAGERS)),
):
    return service.list_products(db, q, category_id, active, price_missing, page, page_size, accessories)


@router.get("/categories", response_model=list[CategoryResponse])
def list_categories(db: Session = Depends(get_db), user: dict = Depends(require_roles(*PICKERS))):
    return service.list_categories(db)


@router.patch("/categories/{category_id}", response_model=CategoryResponse)
def update_category(category_id: str, payload: CategoryUpdate, db: Session = Depends(get_db),
                    user: dict = Depends(require_roles(*MANAGERS))):
    """6d: a category's security deposit per unit (Rental parts). DD-021: and its "along with"
    text. Audited."""
    return service.update_category(db, category_id, payload.model_dump(exclude_unset=True), user)


@router.get("/categories/{category_id}/history")
def category_history(category_id: str, db: Session = Depends(get_db),
                     user: dict = Depends(require_roles(*MANAGERS))):
    """6d: the audit trail of a category's deposit changes."""
    return service.category_history(db, category_id)


@router.get("/search", response_model=list[ProductResponse])
def search_products(
    q: str | None = Query(default=None, max_length=100),
    category_id: str | None = None,
    limit: int = Query(default=10, ge=1, le=25),
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*PICKERS)),
):
    return service.search_products(db, q, category_id, limit)


@router.get("/export")
def export_products(db: Session = Depends(get_db), user: dict = Depends(require_roles(*MANAGERS))):
    return Response(service.export_xlsx(db),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="products.xlsx"'})


@router.post("/import", response_model=ImportResult)
async def import_products(
    file: UploadFile = File(...),
    dry_run: bool = Query(default=True),
    db: Session = Depends(get_db),
    user: dict = Depends(require_roles(*MANAGERS)),
):
    data = await file.read(service.MAX_IMPORT_BYTES + 1)
    return service.import_xlsx(db, data, dry_run, user)


@router.post("", response_model=ProductResponse, status_code=201)
def create_product(payload: ProductCreate, db: Session = Depends(get_db),
                   user: dict = Depends(require_roles(*MANAGERS))):
    return service.create_product(db, payload.model_dump(), user)


@router.get("/{product_id}", response_model=ProductResponse)
def get_product(product_id: str, db: Session = Depends(get_db),
                user: dict = Depends(require_roles(*MANAGERS))):
    return service.get_product(db, product_id)


@router.get("/{product_id}/history")
def product_history(product_id: str, db: Session = Depends(get_db),
                    user: dict = Depends(require_roles(*MANAGERS))):
    return service.product_history(db, product_id)


@router.patch("/{product_id}", response_model=ProductResponse)
def update_product(product_id: str, payload: ProductUpdate, db: Session = Depends(get_db),
                   user: dict = Depends(require_roles(*MANAGERS))):
    return service.update_product(db, product_id, payload.model_dump(exclude_unset=True), user)


@router.post("/{product_id}/deactivate", response_model=ProductResponse)
def deactivate_product(product_id: str, db: Session = Depends(get_db),
                       user: dict = Depends(require_roles(*MANAGERS))):
    return service.set_active(db, product_id, False, user)


@router.post("/{product_id}/activate", response_model=ProductResponse)
def activate_product(product_id: str, db: Session = Depends(get_db),
                     user: dict = Depends(require_roles(*MANAGERS))):
    return service.set_active(db, product_id, True, user)
