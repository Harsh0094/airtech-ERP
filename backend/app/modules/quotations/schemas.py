from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.modules.enquiries.schemas import LostReason

QuotationCategory = Literal["Outright Sale", "Airtime/Frequency", "Rental", "CAMC", "NAMC"]
QuotationStatus = Literal["Draft", "Pending Approval", "Sent", "Under Negotiation", "Won", "Lost", "Expired", "Superseded", "Cancelled"]

class QuotationItemIn(BaseModel):
    description: str = Field(min_length=1, max_length=2000)
    # Optional link to the product master (Phase 2). Free-text lines leave it empty.
    product_id: UUID | None = None
    product_code: str | None = Field(default=None, max_length=120)
    quantity: Decimal = Field(gt=0)
    unit: str = Field(default="Nos", max_length=60)
    rate: Decimal = Field(ge=0)
    rate_unit: str | None = Field(default=None, max_length=100)
    duration: Decimal = Field(default=Decimal("1"), gt=0)
    payment_terms: str | None = None
    billing_terms: str | None = None
    position: int = Field(default=1, ge=1)

class DamageRow(BaseModel):
    """DD-013: one row of the rental damage-charge table."""
    sr: int | None = None
    description: str = Field(min_length=1, max_length=500)
    rate: str = Field(max_length=60)
    equipment: str | None = Field(default=None, max_length=40)


class ScopeClause(BaseModel):
    """DD-013: one Scope of Work clause, optionally carrying the damage-charge table."""
    text: str = Field(max_length=5000)
    damage_table: list[DamageRow] | None = None
    table_note: str | None = Field(default=None, max_length=1000)


class ScopePreviewItem(BaseModel):
    description: str | None = Field(default=None, max_length=2000)
    product_id: UUID | None = None
    product_code: str | None = Field(default=None, max_length=120)


class ScopePreviewIn(BaseModel):
    """DD-013: inputs for the default Scope of Work of a new quotation."""
    enquiry_id: UUID
    category: QuotationCategory
    security_deposit: Decimal = Field(default=0, ge=0)
    items: list[ScopePreviewItem] = Field(default_factory=list, max_length=500)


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
    # DD-011: omit terms to have them generated from the master for this category plus the
    # chosen Payment/Billing options. A list (even empty) is stored exactly as sent.
    terms: list[str] | None = None
    payment_terms: str | None = Field(default=None, max_length=120)
    billing_terms: str | None = Field(default=None, max_length=120)
    # DD-013: omit to get the default scope (the standard rental clauses for Rental, none
    # otherwise). A list (even empty) is stored as sent. Plain strings are accepted.
    scope_clauses: list[ScopeClause | str] | None = None
    # DD-012: Airtech users who met the customer, and the letter body (generated when omitted).
    attendees: list[UUID] = Field(default_factory=list)
    body_text: str | None = Field(default=None, max_length=5000)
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
    payment_terms: str | None = Field(default=None, max_length=120)
    billing_terms: str | None = Field(default=None, max_length=120)
    scope_clauses: list[ScopeClause | str] | None = None
    attendees: list[UUID] | None = None
    body_text: str | None = Field(default=None, max_length=5000)
    items: list[QuotationItemIn] | None = None

class SentConfirmation(BaseModel):
    recipient: str = Field(min_length=1, max_length=320)
    channel: Literal["Email", "WhatsApp", "Hand Delivery", "Other"] = "Email"
    sent_at: datetime | None = None
    follow_up_at: datetime | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def times_have_zone(self):
        for label, value in (("Sent time", self.sent_at), ("Follow-up time", self.follow_up_at)):
            if value is not None and value.tzinfo is None:
                raise ValueError(f"{label} must include a timezone")
        return self

class BodyPreviewIn(BaseModel):
    """DD-012: inputs for the generated letter body."""
    enquiry_id: UUID
    attendees: list[UUID] = Field(default_factory=list)
    requirement: str | None = None
    subject: str | None = None


class OutlookDraftIn(BaseModel):
    """DD-012: the Send quotation form. The ERP returns an unsent .eml draft for Outlook."""
    to: list[EmailStr] = Field(min_length=1, max_length=20)
    cc: list[EmailStr] = Field(default_factory=list, max_length=20)
    subject: str = Field(min_length=1, max_length=1000)
    body: str = Field(min_length=1, max_length=20000)
    follow_up_at: datetime | None = None

    @model_validator(mode="after")
    def follow_up_has_zone(self):
        if self.follow_up_at is not None and self.follow_up_at.tzinfo is None:
            raise ValueError("Follow-up time must include a timezone")
        return self


CustomerOutcome = Literal["Won", "Negotiation", "Revision Requested", "Lost"]


class CustomerResponse(BaseModel):
    """The customer's response to a sent quotation (PRD §10.5, DD-009)."""
    outcome: CustomerOutcome
    notes: str | None = Field(default=None, max_length=3000)
    lost_reason: LostReason | None = None
    lost_reason_details: str | None = Field(default=None, max_length=2000)
    revision_details: str | None = Field(default=None, max_length=3000)
    follow_up_at: datetime | None = None

    @model_validator(mode="after")
    def outcome_details(self):
        if self.outcome == "Lost":
            if self.lost_reason is None:
                raise ValueError("Choose why the customer rejected the quotation")
            if not self.lost_reason_details or not self.lost_reason_details.strip():
                raise ValueError("Describe why the customer rejected the quotation")
        if self.outcome == "Revision Requested" and (not self.revision_details or not self.revision_details.strip()):
            raise ValueError("Describe what the customer wants changed")
        if self.follow_up_at is not None and self.follow_up_at.tzinfo is None:
            raise ValueError("Follow-up time must include a timezone")
        return self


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
    payment_terms: str | None = None
    billing_terms: str | None = None
    master_terms_snapshot: dict | list | None = None
    scope_clauses: list[dict] = []
    scope_subtitle: str | None = None
    attendees: list[str] = []
    attendee_names: list[str] = []
    body_text: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
