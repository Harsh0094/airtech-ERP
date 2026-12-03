
from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import require_roles
from app.modules.enquiries.contact import check_contact_update

from app.modules.enquiries.schemas import (
    EnquiryCreate,
    EnquiryResponse,
    EnquiryUpdate,
    EnquiryAssign,
    EnquiryStatusUpdate,
    EnquiryMarkLost,
    EnquiryReopen,
    EnquiryFollowUpUpdate,
)

from app.modules.enquiries.service import (
    create_enquiry,
    get_enquiries,
    get_lost_enquiries,
    enquiry_assignment_history,
    enquiry_lost_cycles,
    enquiry_status_history,
    get_enquiry_by_id,
    update_enquiry,
    assign_enquiry,
    update_enquiry_status,
    mark_enquiry_lost,
    reopen_enquiry,
    update_enquiry_follow_up,
)


router = APIRouter(
    prefix="/enquiries",
    tags=["Sales Enquiries"],
)


@router.get("/lost")
def list_lost_enquiries(
    lost_from: datetime | None = None,
    lost_to: datetime | None = None,
    reason: str | None = None,
    employee_id: str | None = None,
    customer: str | None = None,
    amount_min: Decimal | None = None,
    amount_max: Decimal | None = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles("Admin", "Sales", "Sales Manager", "SDE")),
):
    return get_lost_enquiries(db, lost_from, lost_to, reason, employee_id, customer,
                              current_user, amount_min, amount_max)


@router.get("/{enquiry_id}/assignment-history")
def assignment_history(enquiry_id: str, db: Session = Depends(get_db),
                       current_user: dict = Depends(require_roles("Admin", "Sales", "Sales Manager", "SDE"))):
    if get_enquiry_by_id(db, enquiry_id, current_user) is None:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    return enquiry_assignment_history(db, enquiry_id)


@router.get("/{enquiry_id}/status-history")
def status_history(enquiry_id: str, db: Session = Depends(get_db),
                   current_user: dict = Depends(require_roles("Admin", "Sales", "Sales Manager", "SDE"))):
    """Every status change of the enquiry, oldest first (DESIGN_DECISIONS.md DD-003)."""
    if get_enquiry_by_id(db, enquiry_id, current_user) is None:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    return enquiry_status_history(db, enquiry_id)


@router.get("/{enquiry_id}/lost-cycles")
def lost_cycles(enquiry_id: str, db: Session = Depends(get_db),
                current_user: dict = Depends(require_roles("Admin", "Sales", "Sales Manager", "SDE"))):
    if get_enquiry_by_id(db, enquiry_id, current_user) is None:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    return enquiry_lost_cycles(db, enquiry_id)


# ==============================
# CREATE ENQUIRY
# Allowed: Admin, Sales, Sales Manager, SDE
# ==============================

@router.post(
    "/",
    response_model=EnquiryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_enquiry_endpoint(
    enquiry_data: EnquiryCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(
        require_roles("Admin", "Sales", "Sales Manager", "SDE")
    ),
):
    new_enquiry = create_enquiry(
        db=db,
        enquiry_data=enquiry_data.model_dump(),
        current_user=current_user,
    )

    return new_enquiry


# ==============================
# GET ALL ENQUIRIES
# Allowed: Admin, Sales, Sales Manager, Order / Store, Store Team, Accounts, SDE
# Store roles see only enquiries with an SOR (DD-005).
# ==============================

@router.get(
    "/",
    response_model=list[EnquiryResponse],
)
def get_enquiries_endpoint(
    db: Session = Depends(get_db),
    current_user: dict = Depends(
        require_roles(
            "Admin",
            "Sales",
            "Sales Manager",
            "Order / Store",
            "Store Team",
            "Accounts",
            "SDE",
        )
    ),
):
    return get_enquiries(db=db, current_user=current_user)


# ==============================
# GET ENQUIRY BY ID
# Allowed: Admin, Sales, Sales Manager, Order / Store, Store Team, Accounts, SDE
# Store roles see only enquiries with an SOR (DD-005).
# ==============================

@router.get(
    "/{enquiry_id}",
    response_model=EnquiryResponse,
)
def get_enquiry_by_id_endpoint(
    enquiry_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(
        require_roles(
            "Admin",
            "Sales",
            "Sales Manager",
            "Order / Store",
            "Store Team",
            "Accounts",
            "SDE",
        )
    ),
):
    enquiry = get_enquiry_by_id(
        db=db,
        enquiry_id=enquiry_id,
        current_user=current_user,
    )

    if enquiry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Enquiry not found",
        )

    return enquiry


# ==============================
# UPDATE ENQUIRY
# Allowed: Admin, Sales, Sales Manager, SDE
# Assignment cannot be changed through this endpoint.
# ==============================

@router.put(
    "/{enquiry_id}",
    response_model=EnquiryResponse,
)
def update_enquiry_endpoint(
    enquiry_id: str,
    enquiry_data: EnquiryUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(
        require_roles("Admin", "Sales", "Sales Manager", "SDE")
    ),
):
    existing_enquiry = get_enquiry_by_id(
        db=db,
        enquiry_id=enquiry_id,
        current_user=current_user,
    )

    if existing_enquiry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Enquiry not found",
        )

    try:
        changes = check_contact_update(
            dict(existing_enquiry), enquiry_data.model_dump(exclude_unset=True)
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    updated_enquiry = update_enquiry(
        db=db,
        enquiry_id=enquiry_id,
        enquiry_data=changes,
    )

    return updated_enquiry


# ==============================
# ASSIGN / REASSIGN ENQUIRY
# Allowed: Admin, Sales Manager, SDE
# ==============================

@router.patch(
    "/{enquiry_id}/assign",
    response_model=EnquiryResponse,
)
def assign_enquiry_endpoint(
    enquiry_id: str,
    assignment_data: EnquiryAssign,
    db: Session = Depends(get_db),
    current_user: dict = Depends(
        require_roles("Admin", "Sales Manager", "SDE")
    ),
):
    result, error = assign_enquiry(
        db=db,
        enquiry_id=enquiry_id,
        assigned_to_user_id=assignment_data.assigned_to_user_id,
        current_user=current_user,
    )

    if error:
        if error in (
            "Enquiry not found",
            "User not found",
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=error,
            )

        if error == "User is inactive and cannot be assigned":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error,
            )

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=error,
        )

    return result


# ==============================
# ENQUIRY LIFECYCLE ENDPOINTS
# ==============================


# ==============================
# UPDATE ENQUIRY STATUS
# Allowed: Admin, Sales, Sales Manager, SDE
# ==============================

@router.patch(
    "/{enquiry_id}/status",
    response_model=EnquiryResponse,
)
def update_enquiry_status_endpoint(
    enquiry_id: str,
    status_data: EnquiryStatusUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(
        require_roles("Admin", "Sales", "Sales Manager", "SDE")
    ),
):
    if get_enquiry_by_id(db, enquiry_id, current_user) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Enquiry not found")
    result, error = update_enquiry_status(
        db=db,
        enquiry_id=enquiry_id,
        new_status=status_data.status,
        current_user=current_user,
        reason=status_data.reason,
    )

    if error:
        if error == "Enquiry not found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=error,
            )

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=error,
        )

    return result


# ==============================
# MARK ENQUIRY AS LOST
# Allowed: Admin, Sales, Sales Manager, SDE
# ==============================

@router.patch(
    "/{enquiry_id}/lost",
    response_model=EnquiryResponse,
)
def mark_enquiry_lost_endpoint(
    enquiry_id: str,
    lost_data: EnquiryMarkLost,
    db: Session = Depends(get_db),
    current_user: dict = Depends(
        require_roles("Admin", "Sales", "Sales Manager", "SDE")
    ),
):
    if get_enquiry_by_id(db, enquiry_id, current_user) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Enquiry not found")
    result, error = mark_enquiry_lost(
        db=db,
        enquiry_id=enquiry_id,
        lost_reason=lost_data.lost_reason,
        lost_reason_details=lost_data.lost_reason_details,
        remarks=lost_data.remarks,
        current_user=current_user,
    )

    if error:
        if error == "Enquiry not found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=error,
            )

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=error,
        )

    return result


# ==============================
# REOPEN LOST ENQUIRY
# Allowed: Admin, Sales Manager
# ==============================

@router.patch(
    "/{enquiry_id}/reopen",
    response_model=EnquiryResponse,
)
def reopen_enquiry_endpoint(
    enquiry_id: str,
    reopen_data: EnquiryReopen,
    db: Session = Depends(get_db),
    current_user: dict = Depends(
        require_roles("Admin", "Sales Manager")
    ),
):
    result, error = reopen_enquiry(
        db=db,
        enquiry_id=enquiry_id,
        reopen_note=reopen_data.reopen_note,
        assignment=reopen_data.assignment,
        assigned_to_user_id=reopen_data.assigned_to_user_id,
        current_user=current_user,
    )

    if error:
        if error == "Enquiry not found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=error,
            )

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=error,
        )

    return result


# ==============================
# UPDATE ENQUIRY FOLLOW-UP
# Allowed: Admin, Sales, Sales Manager, SDE
# ==============================

@router.patch(
    "/{enquiry_id}/follow-up",
    response_model=EnquiryResponse,
)
def update_enquiry_follow_up_endpoint(
    enquiry_id: str,
    follow_up_data: EnquiryFollowUpUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(
        require_roles("Admin", "Sales", "Sales Manager", "SDE")
    ),
):
    if get_enquiry_by_id(db, enquiry_id, current_user) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Enquiry not found")
    result, error = update_enquiry_follow_up(
        db=db,
        enquiry_id=enquiry_id,
        next_follow_up_at=follow_up_data.next_follow_up_at,
        remarks=follow_up_data.remarks,
    )

    if error:
        if error == "Enquiry not found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=error,
            )

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=error,
        )

    return result
