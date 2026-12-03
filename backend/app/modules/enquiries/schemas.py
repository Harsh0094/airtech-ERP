
from datetime import datetime
from uuid import UUID
from typing import Literal, get_args

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.modules.enquiries.contact import (
    DEFAULT_COUNTRY_CODE, NEED_ONE_PHONE, clean_country_code, clean_landline, clean_mobile,
)

# Must match ck_sales_enquiries_type / ck_sales_enquiries_category (migration 013).
EnquiryType = Literal["New Client", "Existing Client - Repeat Order", "Maintenance Renewal", "Service Query"]
EnquiryCategory = Literal["Outright Sale", "Rental", "Airtime/Frequency", "CAMC", "NAMC"]


# ==============================
# CREATE ENQUIRY
# ==============================

class EnquiryCreate(BaseModel):
    customer_id: UUID | None = None
    # Printed after "M/s." and labelled "Company name" (DD-016 rule 1).
    customer_name: str
    # Legacy field, still accepted from older clients. The UI no longer sends it.
    company_name: str | None = None
    contact_person: str | None = None
    contact_designation: str | None = Field(default=None, max_length=160)
    email: EmailStr
    phone_country_code: str = DEFAULT_COUNTRY_CODE
    phone: str | None = None
    landline_number: str | None = None
    meeting_with: list[str] | None = None
    address: str | None = None
    site_name: str | None = None
    site_address: str | None = None
    enquiry_type: EnquiryType
    enquiry_category: EnquiryCategory
    requirement: str
    source: str | None = None
    next_follow_up_at: datetime | None = None
    remarks: str | None = None
    contact_id: UUID | None = None

    @field_validator("customer_name")
    @classmethod
    def validate_company_name(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Company name is required")
        return value

    @field_validator(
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

    @field_validator("contact_person", "contact_designation", "company_name")
    @classmethod
    def blank_to_none(cls, value):
        if value is None:
            return None
        return value.strip() or None

    @model_validator(mode="after")
    def validate_phones(self):
        self.phone_country_code = clean_country_code(self.phone_country_code)
        self.phone = clean_mobile(self.phone, self.phone_country_code)
        self.landline_number = clean_landline(self.landline_number)
        if not self.phone and not self.landline_number:
            raise ValueError(NEED_ONE_PHONE)
        return self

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


# ==============================
# ENQUIRY RESPONSE
# ==============================

class EnquiryResponse(BaseModel):
    enquiry_id: UUID
    enquiry_number: str
    customer_id: UUID | None = None
    customer_name: str
    company_name: str | None = None
    contact_person: str | None = None
    contact_designation: str | None = None
    # Read as stored, so rows saved before DD-016 still load.
    email: str | None = None
    phone_country_code: str | None = None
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
    won_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    contact_id: UUID | None = None


# ==============================
# UPDATE ENQUIRY
# ==============================

class EnquiryUpdate(BaseModel):
    customer_id: UUID | None = None
    customer_name: str | None = None
    company_name: str | None = None
    contact_person: str | None = None
    contact_designation: str | None = Field(default=None, max_length=160)
    email: EmailStr | None = None
    phone_country_code: str | None = None
    # Mobile digits are checked against the merged country code by the endpoint
    # (enquiries.contact.clean_mobile), together with the mobile-or-landline rule.
    phone: str | None = None
    landline_number: str | None = None
    meeting_with: list[str] | None = None
    address: str | None = None
    site_name: str | None = None
    site_address: str | None = None
    enquiry_type: EnquiryType | None = None
    enquiry_category: EnquiryCategory | None = None
    requirement: str | None = None
    source: str | None = None
    next_follow_up_at: datetime | None = None
    remarks: str | None = None
    contact_id: UUID | None = None

    @field_validator(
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

    @field_validator("customer_name")
    @classmethod
    def validate_optional_company_name(cls, value):
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Company name is required")
        return value

    @field_validator("email")
    @classmethod
    def email_cannot_be_cleared(cls, value):
        if value is None:
            raise ValueError("Email is required")
        return value

    @field_validator("phone_country_code")
    @classmethod
    def validate_country_code(cls, value):
        return None if value is None else clean_country_code(value)

    @field_validator("phone")
    @classmethod
    def blank_phone_to_none(cls, value):
        if value is None:
            return None
        return value.strip() or None

    @field_validator("landline_number")
    @classmethod
    def validate_landline(cls, value):
        return clean_landline(value)

    @field_validator("contact_person", "contact_designation")
    @classmethod
    def blank_contact_to_none(cls, value):
        if value is None:
            return None
        return value.strip() or None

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


# ==============================
# ASSIGN ENQUIRY
# ==============================

class EnquiryAssign(BaseModel):
    assigned_to_user_id: UUID


# ==============================
# ENQUIRY LIFECYCLE SCHEMAS
# ==============================

EnquiryStatus = Literal[
    "New",
    "Quotation in Progress",
    "Quotation Sent",
    "Follow-up",
    "Customer Confirmed",
    "PO Sent",
    "On Hold",
    "Lost",
    "Won",
    "Order Requested",
    "Order Rejected – Sales Follow-up",
    "Expired",
]


class EnquiryStatusUpdate(BaseModel):
    status: EnquiryStatus
    reason: str | None = Field(default=None, max_length=2000)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value):
        if value is None:
            return None
        return value.strip() or None


LostReason = Literal[
    "Price Too High",
    "Competitor Selected",
    "Customer Cancelled Requirement",
    "Budget Not Available",
    "Requirement Postponed",
    "Technical Mismatch",
    "Customer Not Responding",
    "Delivery Timeline Issue",
    "Duplicate Enquiry",
    "Other",
]
LOST_REASONS = frozenset(get_args(LostReason))


class EnquiryMarkLost(BaseModel):
    lost_reason: LostReason

    lost_reason_details: str
    remarks: str

    @field_validator("lost_reason_details", "remarks")
    @classmethod
    def validate_lost_text(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("This field is mandatory")

        return value

class EnquiryReopen(BaseModel):
    reopen_note: str
    assignment: Literal["Restore Previous Owner", "Assign New", "Leave Unassigned"] = "Restore Previous Owner"
    assigned_to_user_id: UUID | None = None

    @field_validator("reopen_note")
    @classmethod
    def validate_reopen_note(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Reopening note is mandatory")

        return value

    @model_validator(mode="after")
    def validate_reopen_assignment(self):
        if self.assignment == "Assign New" and self.assigned_to_user_id is None:
            raise ValueError("assigned_to_user_id is required when assigning a new owner")
        if self.assignment != "Assign New" and self.assigned_to_user_id is not None:
            raise ValueError("assigned_to_user_id is only allowed when assignment is Assign New")
        return self


# ==============================
# UPDATE ENQUIRY FOLLOW-UP
# ==============================

class EnquiryFollowUpUpdate(BaseModel):
    next_follow_up_at: datetime | None = None
    remarks: str | None = None

    @field_validator("remarks")
    @classmethod
    def validate_follow_up_remarks(cls, value):
        if value is None:
            return None

        value = value.strip()

        if not value:
            raise ValueError("Remarks cannot be empty")

        return value

    @model_validator(mode="after")
    def validate_at_least_one_follow_up_field(self):
        if (
            self.next_follow_up_at is None
            and self.remarks is None
        ):
            raise ValueError(
                "At least one follow-up field must be provided"
            )

        return self
