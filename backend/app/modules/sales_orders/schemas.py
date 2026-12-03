from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


class PurchaseDocumentCreate(BaseModel):
    enquiry_id: UUID
    customer_id: UUID | None = None
    quotation_id: UUID | None = None
    document_type: Literal["PO", "WO"]
    document_number: str = Field(min_length=1, max_length=120)
    document_date: date | None = None
    amount: Decimal | None = Field(default=None, ge=0)
    notes: str | None = None


class PurchaseDocumentAmendment(BaseModel):
    amendment_number: str = Field(min_length=1, max_length=120)
    amendment_date: date
    details: str = Field(min_length=1, max_length=5000)
    impact_notes: str | None = None


class SorItem(BaseModel):
    description: str = Field(min_length=1, max_length=1000)
    product_code: str | None = None
    quantity: Decimal = Field(gt=0)
    unit: str = "Nos"
    rate: Decimal = Field(ge=0)
    # DD-014: the quotation part the line came from ("Part A", "Part B", …), if any.
    part: str | None = Field(default=None, max_length=40)


class SorCreate(BaseModel):
    enquiry_id: UUID
    customer_id: UUID | None = None
    purchase_document_id: UUID
    quotation_id: UUID
    previous_sor_id: UUID | None = None
    change_request_id: UUID | None = None
    items: list[SorItem] = Field(min_length=1)
    notes: str | None = None
    delivery_date: date
    delivery_address: str = Field(min_length=1, max_length=500)
    payment_terms: str | None = Field(default=None, max_length=500)

    @field_validator("delivery_address")
    @classmethod
    def address_not_blank(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Enter the delivery address")
        return value

    @field_validator("payment_terms")
    @classmethod
    def blank_terms_are_none(cls, value):
        return value.strip() or None if value is not None else None

    @field_validator("delivery_date")
    @classmethod
    def delivery_not_in_past(cls, value):
        # India is ahead of UTC, so the UTC date is never later than the user's local date.
        if value < datetime.now(timezone.utc).date():
            raise ValueError("Delivery date cannot be in the past")
        return value


class SorReview(BaseModel):
    decision: Literal["Approved", "Rejected"]
    rejection_category: str | None = Field(default=None, max_length=120)
    remarks: str | None = None
    affected_items: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_rejection_detail(self):
        if self.decision == "Rejected" and (not self.rejection_category or not self.remarks or not self.remarks.strip()):
            raise ValueError("Rejection category and remarks are required")
        if self.decision == "Rejected" and not any(item and item.strip() for item in self.affected_items):
            raise ValueError("At least one affected item is required when rejecting an SOR")
        if self.decision == "Approved" and (self.rejection_category or self.affected_items):
            raise ValueError("Approval cannot include rejection details")
        return self


class ChangeRequestCreate(BaseModel):
    enquiry_id: UUID
    previous_sor_id: UUID
    category: Literal["Operational", "Commercial"]
    details: str = Field(min_length=1, max_length=5000)
    attachment_refs: list[str] = Field(default_factory=list)


class ChangeRequestDecision(BaseModel):
    decision: Literal["Approved", "Rejected", "Clarification"]
    remarks: str | None = None

    @model_validator(mode="after")
    def require_reason(self):
        if self.decision == "Rejected" and (not self.remarks or not self.remarks.strip()):
            raise ValueError("A rejection reason is required")
        return self


class ChangeRequestResponse(BaseModel):
    response: str = Field(min_length=1, max_length=5000)


class DeliveryCreate(BaseModel):
    delivered_at: date
    quantities: dict[str, Decimal]
    remarks: str | None = None
    attachment_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def positive_quantities(self):
        if not self.quantities or any(q <= 0 for q in self.quantities.values()):
            raise ValueError("Delivery quantities must be positive")
        return self


class OrderProgressUpdate(BaseModel):
    milestone: str = Field(min_length=1, max_length=160)
    status: str = Field(min_length=1, max_length=100)
    details: str | None = Field(default=None, max_length=5000)
