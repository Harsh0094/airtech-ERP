from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.modules.quotations.schemas import QuotationCategory

TermType = Literal["Payment", "Billing"]


class MasterTermIn(BaseModel):
    term_name: str = Field(min_length=1, max_length=200)
    term_text: str = Field(min_length=1, max_length=5000)
    applicable_outright_sale: bool = False
    applicable_airtime_frequency: bool = False
    applicable_rental: bool = False
    applicable_camc: bool = False
    applicable_namc: bool = False
    applicable_accessories: bool = False
    display_order: int = Field(default=0, ge=0, le=100000)

    @field_validator("term_name", "term_text")
    @classmethod
    def not_blank(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class TermOptionIn(BaseModel):
    term_type: TermType
    term_value: str = Field(min_length=1, max_length=120)
    sort_order: int = Field(default=0, ge=0, le=100000)

    @field_validator("term_value")
    @classmethod
    def not_blank(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class TermsPreviewIn(BaseModel):
    category: QuotationCategory
    payment_terms: str | None = Field(default=None, max_length=120)
    billing_terms: str | None = Field(default=None, max_length=120)
    # 6d: validity clauses show the quotation's validity days.
    # DD-016 rule 5: 1-120 days.
    validity_days: int | None = Field(default=None, ge=1, le=120)


class SubjectTemplateIn(BaseModel):
    """DD-016 rule 4: a starting subject the quotation form offers. The sale type only
    sorts the dropdown (templates for the first part's sale type are listed first)."""
    subject_text: str = Field(min_length=1, max_length=1000)
    sale_type: QuotationCategory | None = None
    display_order: int = Field(default=0, ge=0, le=100000)

    @field_validator("subject_text")
    @classmethod
    def not_blank(cls, value):
        value = " ".join(value.split())
        if not value:
            raise ValueError("must not be blank")
        return value
