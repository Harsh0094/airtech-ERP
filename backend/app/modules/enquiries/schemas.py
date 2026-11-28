
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, field_validator


class EnquiryCreate(BaseModel):
    customer_id: UUID | None = None
    customer_name: str
    company_name: str | None = None
    contact_person: str | None = None
    email: EmailStr | None = None
    phone: str
    landline_number: str | None = None
    meeting_with: list[str] | None = None
    address: str | None = None
    site_name: str | None = None
    site_address: str | None = None
    enquiry_type: str
    enquiry_category: str
    requirement: str
    source: str | None = None
    assigned_to_user_id: UUID | None = None
    assigned_to_name: str | None = None
    next_follow_up_at: datetime | None = None
    remarks: str | None = None
    contact_id: UUID | None = None

    @field_validator(
        "customer_name",
        "enquiry_type",
        "enquiry_category",
        "requirement",
    )
    @classmethod
    def validate_required_text(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("This field cannot be empty")

        return value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Contact number is mandatory")

        return value

    @field_validator("meeting_with")
    @classmethod
    def clean_meeting_with(cls, value):
        if value is None:
            return None

        cleaned_names = [
            name.strip()
            for name in value
            if name.strip()
        ]

        return cleaned_names or None


class EnquiryResponse(BaseModel):
    enquiry_id: UUID
    enquiry_number: str
    customer_id: UUID | None = None
    customer_name: str
    company_name: str | None = None
    contact_person: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    landline_number: str | None = None
    meeting_with: list[str] | None = None
    address: str | None = None
    site_name: str | None = None
    site_address: str | None = None
    enquiry_type: str
    enquiry_category: str
    requirement: str
    source: str | None = None
    assigned_to_user_id: UUID | None = None
    assigned_to_name: str | None = None
    created_by_user_id: UUID
    created_by_name: str | None = None
    status: str
    next_follow_up_at: datetime | None = None
    remarks: str | None = None
    lost_reason: str | None = None
    lost_reason_details: str | None = None
    lost_at: datetime | None = None
    lost_by_user_id: UUID | None = None
    reopen_note: str | None = None
    reopened_at: datetime | None = None
    reopened_by_user_id: UUID | None = None
    created_at: datetime
    updated_at: datetime
    contact_id: UUID | None = None


class EnquiryUpdate(BaseModel):
    customer_id: UUID | None = None
    customer_name: str | None = None
    company_name: str | None = None
    contact_person: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    landline_number: str | None = None
    meeting_with: list[str] | None = None
    address: str | None = None
    site_name: str | None = None
    site_address: str | None = None
    enquiry_type: str | None = None
    enquiry_category: str | None = None
    requirement: str | None = None
    source: str | None = None
    assigned_to_user_id: UUID | None = None
    assigned_to_name: str | None = None
    next_follow_up_at: datetime | None = None
    remarks: str | None = None
    contact_id: UUID | None = None

    @field_validator(
        "customer_name",
        "enquiry_type",
        "enquiry_category",
        "requirement",
    )
    @classmethod
    def validate_optional_text(cls, value):
        if value is None:
            return value

        value = value.strip()
        if not value:
            raise ValueError("This field cannot be empty")

        return value

    @field_validator("phone")
    @classmethod
    def validate_optional_phone(cls, value):
        if value is None:
            return value

        value = value.strip()
        if not value:
            raise ValueError("Contact number cannot be empty")

        return value

    @field_validator("meeting_with")
    @classmethod
    def clean_optional_meeting_with(cls, value):
        if value is None:
            return None

        cleaned_names = [
            name.strip()
            for name in value
            if name.strip()
        ]

        return cleaned_names or None
