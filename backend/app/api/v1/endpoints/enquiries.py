
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db

from app.modules.auth.dependencies import require_roles

from app.modules.enquiries.schemas import (
    EnquiryCreate,
    EnquiryResponse,
    EnquiryUpdate,
    EnquiryAssign,
)

from app.modules.enquiries.service import (
    create_enquiry,
    get_enquiries,
    get_enquiry_by_id,
    update_enquiry,
    assign_enquiry,
)


router = APIRouter(
    prefix="/enquiries",
    tags=["Sales Enquiries"],
)


# CREATE ENQUIRY
# Allowed: Admin, Sales, SDE
@router.post(
    "/",
    response_model=EnquiryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_enquiry_endpoint(
    enquiry_data: EnquiryCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles("Admin", "Sales", "SDE")),
):
    new_enquiry = create_enquiry(
        db=db,
        enquiry_data=enquiry_data.model_dump(),
        current_user=current_user,
    )

    return new_enquiry


# GET ALL ENQUIRIES
# Allowed: Admin, Sales, Order / Store, Accounts, SDE
@router.get(
    "/",
    response_model=list[EnquiryResponse],
)
def get_enquiries_endpoint(
    db: Session = Depends(get_db),
    current_user: dict = Depends(
        require_roles("Admin", "Sales", "Order / Store", "Accounts", "SDE")
    ),
):
    enquiries = get_enquiries(db=db)
    return enquiries


# GET ENQUIRY BY ID
# Allowed: Admin, Sales, Order / Store, Accounts, SDE
@router.get(
    "/{enquiry_id}",
    response_model=EnquiryResponse,
)
def get_enquiry_by_id_endpoint(
    enquiry_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(
        require_roles("Admin", "Sales", "Order / Store", "Accounts", "SDE")
    ),
):
    enquiry = get_enquiry_by_id(
        db=db,
        enquiry_id=enquiry_id,
    )

    if enquiry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Enquiry not found",
        )

    return enquiry


# UPDATE ENQUIRY
# Allowed: Admin, Sales, SDE
@router.put(
    "/{enquiry_id}",
    response_model=EnquiryResponse,
)
def update_enquiry_endpoint(
    enquiry_id: str,
    enquiry_data: EnquiryUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(
        require_roles("Admin", "Sales", "SDE")
    ),
):
    existing_enquiry = get_enquiry_by_id(
        db=db,
        enquiry_id=enquiry_id,
    )

    if existing_enquiry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Enquiry not found",
        )

    updated_enquiry = update_enquiry(
        db=db,
        enquiry_id=enquiry_id,
        enquiry_data=enquiry_data.model_dump(exclude_unset=True),
    )

    return updated_enquiry


# ASSIGN / REASSIGN ENQUIRY
# Allowed: Admin, Sales Manager, SDE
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
    )

    if error:
        if error in ("Enquiry not found", "User not found"):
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
