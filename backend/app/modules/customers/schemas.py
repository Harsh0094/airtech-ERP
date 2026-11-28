from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, EmailStr, field_validator


class CustomerCreate(BaseModel):
    name: str
    phone: str | None = None
    email: EmailStr | None = None
    address: str | None = None
    contact_person: str | None = None
    gst_number: str | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Customer name cannot be empty")

        return value
    
    
class CustomerResponse(BaseModel):
    customer_id: UUID
    name: str
    phone: str | None = None
    email: EmailStr | None = None
    address: str | None = None
    contact_person: str | None = None
    gst_number: str | None = None
    created_at: datetime
    updated_at: datetime