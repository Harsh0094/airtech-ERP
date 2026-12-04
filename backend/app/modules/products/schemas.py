from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RentalPeriodUnit = Literal["day", "week", "month", "year"]
RENTAL_PERIOD_UNITS = ("day", "week", "month", "year")


class ProductCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    category_id: str = Field(min_length=1)
    brand: str = Field(min_length=1, max_length=100)
    model_number: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    product_code: str | None = Field(default=None, max_length=100)
    unit: str = Field(default="Nos", min_length=1, max_length=30)
    # Prices may be blank: the product is saved as "price missing" (DD-010).
    sale_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    rental_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    # DD-019: the price per day for Rental lines quoted in Days. Blank = missing, never
    # calculated from the monthly price.
    rental_price_daily: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    rental_period_unit: RentalPeriodUnit = "month"
    gst_rate: Decimal = Field(default=Decimal("18"), ge=0, le=28)
    # DD-014: HSN (goods) / SAC (services) codes, printed under the quotation line.
    hsn_code: str | None = Field(default=None, max_length=20)
    sac_code: str | None = Field(default=None, max_length=20)
    # 6d: security deposit per unit on Rental parts. Blank = the category's value.
    deposit_per_unit: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    # DD-021 (#18): "along with ..." text. Blank = the category's text.
    along_with_text: str | None = Field(default=None, max_length=500)


class ProductUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    category_id: str | None = Field(default=None, min_length=1)
    brand: str | None = Field(default=None, min_length=1, max_length=100)
    model_number: str | None = Field(default=None, min_length=1, max_length=100)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    unit: str | None = Field(default=None, min_length=1, max_length=30)
    sale_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    rental_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    rental_price_daily: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    rental_period_unit: RentalPeriodUnit | None = None
    gst_rate: Decimal | None = Field(default=None, ge=0, le=28)
    hsn_code: str | None = Field(default=None, max_length=20)
    sac_code: str | None = Field(default=None, max_length=20)
    deposit_per_unit: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    along_with_text: str | None = Field(default=None, max_length=500)


class ProductResponse(BaseModel):
    product_id: str
    category_id: str
    category: str | None = None
    product_code: str
    brand: str | None = None
    model_number: str | None = None
    name: str
    description: str | None = None
    unit: str | None = None
    sale_price: float | None = None
    rental_price: float | None = None
    rental_price_daily: float | None = None
    rental_price_daily_missing: bool = True
    rental_period_unit: str | None = None
    gst_rate: float | None = None
    hsn_code: str | None = None
    sac_code: str | None = None
    # DD-015: set on accessories only.
    accessory_type: str | None = None
    inclusion_label: str | None = None
    catalogue_ref: str | None = None
    # 6d: the product's own deposit per unit (None = category value), the category value
    # and the effective one used on Rental parts.
    deposit_per_unit: float | None = None
    category_deposit_per_unit: float | None = None
    deposit_amount: float = 0
    # DD-021 (#18): the product's own text, its category's, and the one the form uses.
    along_with_text: str | None = None
    category_along_with_text: str | None = None
    along_with: str | None = None
    active: bool
    sale_price_missing: bool
    rental_price_missing: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ProductPage(BaseModel):
    items: list[ProductResponse]
    total: int
    page: int
    page_size: int


class CategoryResponse(BaseModel):
    category_id: str
    name: str
    active: bool
    # 6d: security deposit per unit on Rental parts.
    deposit_per_unit: float = 0
    # DD-021 (#18): "along with ..." text added to the description of a picked product.
    along_with_text: str | None = None


class CategoryUpdate(BaseModel):
    """6d: Store Manager / Admin set a category's security deposit per unit. DD-021: and its
    "along with" text (blank clears it)."""
    model_config = ConfigDict(str_strip_whitespace=True)

    deposit_per_unit: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    along_with_text: str | None = Field(default=None, max_length=500)


class ImportRowResult(BaseModel):
    row: int
    status: Literal["create", "update", "error"]
    brand: str | None = None
    model_number: str | None = None
    name: str | None = None
    errors: list[str] = []


class ImportResult(BaseModel):
    dry_run: bool
    saved: bool
    summary: dict[str, int]
    rows: list[ImportRowResult]
