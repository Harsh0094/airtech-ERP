from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.modules.enquiries.schemas import LostReason

# DD-016 rule 7: "Accessories (Outright)" is a quotation part type only (not an enquiry category).
QuotationCategory = Literal["Outright Sale", "Airtime/Frequency", "Rental", "CAMC", "NAMC", "Accessories (Outright)"]
QuotationStatus = Literal["Draft", "Pending Approval", "Sent", "Under Negotiation", "Won", "Lost", "Expired", "Superseded", "Cancelled"]

InclusionSource = Literal["default", "swapped", "extra"]
LineSource = Literal["standard", "kit", "extra"]


class InclusionIn(BaseModel):
    """DD-015 (6c): one accessory included in a radio line ("along with ..."). A snapshot:
    the master is never read again for it."""
    slot_type: str | None = Field(default=None, max_length=40)
    label: str | None = Field(default=None, max_length=100)
    inclusion_label: str | None = Field(default=None, max_length=100)
    product_id: UUID | None = None
    product_code: str | None = Field(default=None, max_length=120)
    name: str | None = Field(default=None, max_length=300)
    qty: Decimal = Field(default=Decimal("1"), gt=0)
    source: InclusionSource = "default"


class LineOrigin(BaseModel):
    """DD-015 (6c): where a line came from and its default values, for the "changed" tag.
    `default` is the snapshot taken when the line was filled (description, quantity, unit,
    rate, hsn_code, sac_code, remark, inclusions)."""
    source: LineSource
    kit_id: str | None = Field(default=None, max_length=64)
    kit_item_id: str | None = Field(default=None, max_length=64)
    link_key: str | None = Field(default=None, max_length=64)
    # Kit lines: the main-line units the quantities were expanded for, and the kit's name,
    # so the form can offer "Update <kit> quantities to x<n>?".
    units: Decimal | None = Field(default=None, gt=0)
    kit_name: str | None = Field(default=None, max_length=200)
    default: dict = Field(default_factory=dict)


# DD-019: a Rental line is quoted per day or per month. None (older lines) = month.
DurationUnit = Literal["day", "month"]


class QuotationItemIn(BaseModel):
    description: str = Field(min_length=1, max_length=2000)
    # Optional link to the product master (Phase 2). Free-text lines leave it empty.
    product_id: UUID | None = None
    product_code: str | None = Field(default=None, max_length=120)
    quantity: Decimal = Field(gt=0)
    unit: str = Field(default="Nos", max_length=60)
    # DD-015 (6c): a Draft line may keep a blank rate (a missing master price is never
    # auto-filled). It counts as 0 in totals and blocks Submit for approval.
    rate: Decimal | None = Field(default=None, ge=0)
    rate_unit: str | None = Field(default=None, max_length=100)
    duration: Decimal = Field(default=Decimal("1"), gt=0)
    duration_unit: DurationUnit | None = None
    # DD-019: printed under the description as a yellow "Note:" (DD-018).
    note: str | None = Field(default=None, max_length=1000)
    payment_terms: str | None = None
    billing_terms: str | None = None
    position: int = Field(default=1, ge=1)
    # DD-014: group within the part (numbering 1a, 1b, 2a … when a part has several groups),
    # HSN / SAC codes, a remark and the installation locations printed under the description.
    group_no: int = Field(default=1, ge=1, le=26)
    hsn_code: str | None = Field(default=None, max_length=20)
    sac_code: str | None = Field(default=None, max_length=20)
    remark: str | None = Field(default=None, max_length=1000)
    locations_title: str | None = Field(default=None, max_length=200)
    locations: list[str] = Field(default_factory=list, max_length=50)
    # DD-015 (6c): included accessories, the origin snapshot and the key that ties kit and
    # extra lines to their main line across replace-all saves.
    inclusions: list[InclusionIn] = Field(default_factory=list, max_length=30)
    origin: LineOrigin | None = None
    link_key: str | None = Field(default=None, max_length=64)

    @field_validator("hsn_code", "sac_code", "remark", "locations_title", "link_key", "note")
    @classmethod
    def _blank_is_none(cls, value):
        value = (value or "").strip()
        return value or None

    @field_validator("locations")
    @classmethod
    def _clean_locations(cls, value):
        cleaned = [str(v).strip() for v in value or [] if str(v).strip()]
        if any(len(v) > 200 for v in cleaned):
            raise ValueError("each location must be at most 200 characters")
        return cleaned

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


class QuotationGroupIn(BaseModel):
    """DD-014: a group of items within a part. The title is shown in the form only."""
    group_no: int = Field(ge=1, le=26)
    title: str | None = Field(default=None, max_length=200)


# Fields that belong to a part. On create / draft edit they are either sent flat (a
# single-part quotation, as before Phase 5) or inside `parts`, never both.
PART_FIELDS = ("category", "tax_percent", "freight", "security_deposit", "terms", "payment_terms",
               "billing_terms", "scope_clauses", "items")


class QuotationPartIn(BaseModel):
    """DD-014: one part (Part A, Part B, …) of a quotation."""
    # An existing part's id on a draft edit: its terms / scope snapshot are kept when
    # `terms` / `scope_clauses` are omitted and the sale type is unchanged.
    part_id: UUID | None = None
    category: QuotationCategory
    title: str | None = Field(default=None, max_length=500)
    # Print GST rows and Grand Total under the part (default: off for Outright Sale).
    show_tax: bool | None = None
    note: str | None = Field(default=None, max_length=3000)
    # DD-019: the unit new Rental lines of this part start with (day or month).
    duration_unit: DurationUnit | None = None
    groups: list[QuotationGroupIn] = Field(default_factory=list, max_length=26)
    tax_percent: Decimal = Field(default=Decimal("18"), ge=0, le=100)
    freight: Decimal = Field(default=Decimal("0"), ge=0)
    # 6d: a Rental part's deposit is computed (Σ qty × deposit per unit). A value sent with
    # deposit_overridden=true is kept and tagged "changed". Unsent = the computed value.
    security_deposit: Decimal | None = Field(default=None, ge=0)
    deposit_overridden: bool | None = None
    # DD-021: Rental parts: "auto" computes the deposit, "none" charges none. Unsent = the
    # stored part's choice, else the Admin default (quotation.rental_deposit_default).
    deposit_mode: Literal["auto", "none"] | None = None
    terms: list[str] | None = None
    payment_terms: str | None = Field(default=None, max_length=120)
    billing_terms: str | None = Field(default=None, max_length=120)
    scope_clauses: list[ScopeClause | str] | None = None
    items: list[QuotationItemIn] = Field(min_length=1)


def _check_parts_or_flat(model, require_flat: bool):
    if model.parts is None:
        if require_flat:
            missing = [f for f in ("category", "items") if getattr(model, f) is None]
            if missing:
                raise ValueError("Send either parts or " + " and ".join(missing))
        return model
    mixed = sorted(f for f in PART_FIELDS if f in model.model_fields_set)
    if mixed:
        raise ValueError("When parts are sent, these belong inside a part: " + ", ".join(mixed))
    return model


class QuotationCreate(BaseModel):
    enquiry_id: UUID
    # Flat single-part fields (the only form before Phase 5). With `parts`, leave them out.
    category: QuotationCategory | None = None
    subject: str = Field(min_length=1, max_length=1000)
    requirement: str | None = None
    validity_days: int = Field(default=30, ge=1, le=120)  # DD-016 rule 5
    tax_percent: Decimal = Field(default=18, ge=0, le=100)
    freight: Decimal = Field(default=0, ge=0)
    security_deposit: Decimal = Field(default=0, ge=0)
    # DD-018: "GST" prints one GST row (default), "CGST/SGST" the two halves, "IGST" one row.
    tax_type: Literal["GST", "CGST/SGST", "IGST"] = "GST"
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
    items: list[QuotationItemIn] | None = Field(default=None, min_length=1)
    # DD-014: Part A, Part B, … (at most 8).
    parts: list[QuotationPartIn] | None = Field(default=None, min_length=1, max_length=26)  # DD-016: A-Z

    @model_validator(mode="after")
    def _parts_or_flat(self):
        return _check_parts_or_flat(self, require_flat=True)

class QuotationDraftUpdate(BaseModel):
    subject: str | None = Field(default=None, max_length=1000)
    requirement: str | None = None
    validity_days: int | None = Field(default=None, ge=1, le=120)  # DD-016 rule 5
    tax_percent: Decimal | None = Field(default=None, ge=0, le=100)
    freight: Decimal | None = Field(default=None, ge=0)
    security_deposit: Decimal | None = Field(default=None, ge=0)
    tax_type: Literal["GST", "CGST/SGST", "IGST"] | None = None
    terms: list[str] | None = None
    payment_terms: str | None = Field(default=None, max_length=120)
    billing_terms: str | None = Field(default=None, max_length=120)
    scope_clauses: list[ScopeClause | str] | None = None
    attendees: list[UUID] | None = None
    body_text: str | None = Field(default=None, max_length=5000)
    items: list[QuotationItemIn] | None = None
    # DD-014: replaces every part (and its items) of the draft.
    parts: list[QuotationPartIn] | None = Field(default=None, min_length=1, max_length=26)  # DD-016: A-Z

    @model_validator(mode="after")
    def _parts_or_flat(self):
        return _check_parts_or_flat(self, require_flat=False)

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

class EmailSentConfirmation(BaseModel):
    """DD-017: "Mark as sent" after the Outlook draft was sent. Recipients, PDF mode and
    attachments come from the draft; the follow-up defaults to the draft's."""
    sent_at: datetime | None = None
    follow_up_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)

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
    # 6d: a multi-part letter leaves out "We have pleasure in quoting for the same as under:".
    part_count: int = Field(default=1, ge=1, le=26)


class OutlookDraftIn(BaseModel):
    """DD-012: the Send quotation form. The ERP returns an unsent .eml draft for Outlook."""
    to: list[EmailStr] = Field(min_length=1, max_length=20)
    cc: list[EmailStr] = Field(default_factory=list, max_length=20)
    subject: str = Field(min_length=1, max_length=1000)
    body: str = Field(min_length=1, max_length=20000)
    follow_up_at: datetime | None = None
    # DD-016 rule 8: one PDF with every part, or one PDF per part in the same email.
    pdf_mode: Literal["combined", "per_part"] = "combined"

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
