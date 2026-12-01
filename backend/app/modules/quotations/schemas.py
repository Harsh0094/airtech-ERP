from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field, field_validator, model_validator

QuotationCategory = Literal["Outright Sale", "Airtime/Frequency", "Rental", "CAMC", "NAMC"]
QuotationStatus = Literal["Draft", "Pending Approval", "Sent", "Under Negotiation", "Won", "Lost", "Expired", "Superseded", "Cancelled"]

class QuotationItemIn(BaseModel):
    description: str = Field(min_length=1, max_length=2000)
    product_code: str | None = Field(default=None, max_length=120)
    quantity: Decimal = Field(gt=0)
    unit: str = Field(default="Nos", max_length=60)
    rate: Decimal = Field(ge=0)
    rate_unit: str | None = Field(default=None, max_length=100)
    duration: Decimal = Field(default=Decimal("1"), gt=0)
    payment_terms: str | None = None
    billing_terms: str | None = None
    position: int = Field(default=1, ge=1)

class QuotationCreate(BaseModel):
    enquiry_id: UUID
    category: QuotationCategory
    subject: str = Field(min_length=1, max_length=1000)
    requirement: str | None = None
    validity_days: int = Field(default=30, ge=1, le=365)
    tax_percent: Decimal = Field(default=18, ge=0, le=100)
    freight: Decimal = Field(default=0, ge=0)
    security_deposit: Decimal = Field(default=0, ge=0)
    tax_type: Literal["GST", "IGST"] = "GST"
    terms: list[str] = Field(default_factory=list)
    scope_clauses: list[str] = Field(default_factory=list)
    items: list[QuotationItemIn] = Field(min_length=1)

class QuotationDraftUpdate(BaseModel):
    subject: str | None = Field(default=None, max_length=1000)
    requirement: str | None = None
    validity_days: int | None = Field(default=None, ge=1, le=365)
    tax_percent: Decimal | None = Field(default=None, ge=0, le=100)
    freight: Decimal | None = Field(default=None, ge=0)
    security_deposit: Decimal | None = Field(default=None, ge=0)
    tax_type: Literal["GST", "IGST"] | None = None
    terms: list[str] | None = None
    scope_clauses: list[str] | None = None
    items: list[QuotationItemIn] | None = None

class SentConfirmation(BaseModel):
    recipient: str = Field(min_length=1, max_length=320)
    channel: Literal["Email", "WhatsApp", "Hand Delivery", "Other"] = "Email"
    sent_at: datetime | None = None
    follow_up_at: datetime | None = None
    notes: str | None = None

class StatusChange(BaseModel):
    status: QuotationStatus
    notes: str | None = None

class ApprovalDecision(BaseModel):
    decision: Literal["Approved", "Rejected"]
    comments: str | None = None

    @model_validator(mode="after")
    def require_rejection_comment(self):
        if self.decision == "Rejected" and (not self.comments or not self.comments.strip()):
            raise ValueError("A rejection reason is required")
        return self


class ApprovalRuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    priority: int = Field(default=100, ge=0, le=10000)
    enabled: bool = True
    minimum_amount: Decimal | None = Field(default=None, ge=0)
    maximum_amount: Decimal | None = Field(default=None, ge=0)
    categories: list[str] = Field(default_factory=list)
    customer_ids: list[UUID] = Field(default_factory=list)
    requires_approval: bool = True

    @model_validator(mode="after")
    def valid_amount_range(self):
        if self.minimum_amount is not None and self.maximum_amount is not None and self.maximum_amount < self.minimum_amount:
            raise ValueError("maximum_amount must be greater than or equal to minimum_amount")
        return self

class QuotationResponse(BaseModel):
    quotation_id: UUID
    quotation_number: str
    enquiry_id: UUID
    category: str
    subject: str
    requirement: str | None
    revision: int
    status: str
    approval_status: str | None = None
    approval_history: list[dict] = Field(default_factory=list)
    validity_days: int
    tax_percent: Decimal
    tax_type: str
    freight: Decimal
    security_deposit: Decimal
    subtotal: Decimal
    total_basic_amount: Decimal
    taxable_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    recipient: str | None = None
    sent_at: datetime | None = None
    follow_up_at: datetime | None = None
    items: list[dict] = []
    terms: list[str] = []
    scope_clauses: list[str] = []
    created_at: datetime | None = None
    updated_at: datetime | None = None
