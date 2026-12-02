from typing import Literal

from pydantic import BaseModel, EmailStr

# The role strings used by the role guards (see CLAUDE.md, "Auth and RBAC").
UserRole = Literal["Admin", "Sales", "Sales Manager", "SDE", "Order / Store", "Store Team", "Accounts", "Store Manager"]


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    
class RegisterRequest(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: UserRole = "Sales"


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    user_id: str
    name: str
    email: str
    role: str