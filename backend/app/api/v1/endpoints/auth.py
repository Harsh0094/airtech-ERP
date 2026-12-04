from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import get_current_user_id, require_roles



from app.modules.auth.schemas import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserContactUpdate,
    UserResponse,
    UserRole,
)

from app.modules.auth.service import (
    get_user_by_email,
    register_user,
    get_user_by_id,
    list_users,
    update_user_contact,
    user_out,
)

from app.modules.auth.security import (
    verify_password,
    create_access_token,
    hash_password,
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


# -------------------------
# REGISTER
# Allowed: Admin only. Self-registration is not permitted (PRD §4).
# The Admin chooses the new user's role (default Sales).
# -------------------------
@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    register_data: RegisterRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles("Admin")),
):
    # Hash the password before saving it
    hashed_password = hash_password(
        register_data.password
    )

    new_user = register_user(
        db=db,
        name=register_data.name,
        email=str(register_data.email),
        password_hash=hashed_password,
        role=register_data.role,
    )

    # Email already exists
    if new_user is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    return {
        "user_id": str(new_user["user_id"]),
        "name": new_user["name"],
        "email": new_user["email"],
        "role": new_user["role"],
    }


# -------------------------
# LOGIN
# -------------------------
@router.post(
    "/login",
    response_model=TokenResponse,
)
def login(
    login_data: LoginRequest,
    db: Session = Depends(get_db),
):
    user = get_user_by_email(
        db,
        str(login_data.email),
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if user["status"].lower() != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive",
        )

    password_is_valid = verify_password(
        login_data.password,
        user["password_hash"],
    )

    if not password_is_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    access_token = create_access_token(
        str(user["user_id"])
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
    }
    
# -------------------------
# REFRESH (DD-020: sliding session)
# Allowed: any active user with a valid, unexpired token. An expired token cannot be
# refreshed, so an idle session still ends. Not audited (no business action).
# -------------------------
@router.post(
    "/refresh",
    response_model=TokenResponse,
)
def refresh(
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    user = get_user_by_id(db=db, user_id=user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user["status"].lower() != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive",
        )
    return {
        "access_token": create_access_token(str(user["user_id"])),
        "token_type": "bearer",
    }


# -------------------------
# CURRENT USER
# -------------------------
@router.get(
    "/me",
    response_model=UserResponse,
)
def get_me(
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    user = get_user_by_id(
        db=db,
        user_id=user_id,
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    if user["status"].lower() != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive",
        )

    return user_out(user)


# -------------------------
# UPDATE MY CONTACT NUMBERS (DD-014)
# Allowed: any active user, for their own mobile / tel only.
# -------------------------
@router.patch(
    "/me",
    response_model=UserResponse,
)
def update_me(
    payload: UserContactUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles(*UserRole.__args__)),
):
    user = update_user_contact(db, str(current_user["user_id"]),
                               payload.model_dump(exclude_unset=True), current_user)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user_out(user)


# -------------------------
# UPDATE A USER'S CONTACT NUMBERS (DD-014)
# Allowed: Admin only.
# -------------------------
@router.patch(
    "/users/{user_id}",
    response_model=UserResponse,
)
def update_user(
    user_id: UUID,
    payload: UserContactUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles("Admin")),
):
    user = update_user_contact(db, str(user_id), payload.model_dump(exclude_unset=True), current_user)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user_out(user)


# -------------------------
# USER LIST
# Allowed: roles that assign enquiries (PRD §6), so they can pick an owner.
# Returns active users only.
# -------------------------
@router.get(
    "/users",
    response_model=list[UserResponse],
)
def get_users(
    role: UserRole | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles("Admin", "Sales Manager", "SDE")),
):
    return [user_out(user) for user in list_users(db=db, role=role)]
