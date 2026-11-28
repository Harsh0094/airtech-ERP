from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import get_current_user_id, require_roles

from app.modules.customers.schemas import (
    CustomerCreate,
    CustomerResponse,
)

from app.modules.customers.service import (
    create_customer,
    get_customers,
    get_customer_by_id,
    update_customer,
)


router = APIRouter(
    prefix="/customers",
    tags=["Customers"],
    dependencies=[Depends(get_current_user_id)],
)


# CREATE CUSTOMER
# Allowed: Admin, Sales
@router.post(
    "/",
    response_model=CustomerResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(require_roles("Admin", "Sales"))
    ],
)
def create_customer_endpoint(
    customer_data: CustomerCreate,
    db: Session = Depends(get_db),
):
    new_customer = create_customer(
        db=db,
        customer_data=customer_data.model_dump(),
    )

    return new_customer


# GET ALL CUSTOMERS
# Allowed: Admin, Sales, Order / Store, Accounts
@router.get(
    "/",
    response_model=list[CustomerResponse],
    dependencies=[
        Depends(require_roles("Admin", "Sales", "Order / Store", "Accounts"))
    ],
)
def get_customers_endpoint(
    db: Session = Depends(get_db),
):
    customers = get_customers(db=db)
    return customers


# GET CUSTOMER BY ID
# Allowed: Admin, Sales, Order / Store, Accounts
@router.get(
    "/{customer_id}",
    response_model=CustomerResponse,
    dependencies=[
        Depends(require_roles("Admin", "Sales", "Order / Store", "Accounts"))
    ],
)
def get_customer_by_id_endpoint(
    customer_id: str,
    db: Session = Depends(get_db),
):
    customer = get_customer_by_id(
        db=db,
        customer_id=customer_id,
    )

    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer not found",
        )

    return customer


# UPDATE CUSTOMER
# Allowed: Admin, Sales
@router.put(
    "/{customer_id}",
    response_model=CustomerResponse,
    dependencies=[
        Depends(require_roles("Admin", "Sales"))
    ],
)
def update_customer_endpoint(
    customer_id: str,
    customer_data: CustomerCreate,
    db: Session = Depends(get_db),
):
    updated_customer = update_customer(
        db=db,
        customer_id=customer_id,
        customer_data=customer_data.model_dump(),
    )

    if updated_customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer not found",
        )

    return updated_customer