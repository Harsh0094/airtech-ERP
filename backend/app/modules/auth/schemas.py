from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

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
    # DD-014: printed in the quotation closing block and the email signature.
    mobile: str | None = None
    tel: str | None = None


class UserContactUpdate(BaseModel):
    """PATCH /auth/me and /auth/users/{id}: only the contact numbers. A blank value clears it."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    mobile: str | None = Field(default=None, max_length=40)
    tel: str | None = Field(default=None, max_length=80)