"""Accessory master, compatibility, standard sets and kits (DD-015)."""
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.products.schemas import ProductResponse
from app.modules.quotations.schemas import QuotationCategory

AccessoryType = Literal["Battery", "Charger", "Antenna", "Belt Clip", "Carrying Case", "Earpiece/Headset",
                        "Cable", "Connector", "Power Supply", "Installation", "Other"]
ACCESSORY_TYPES = ("Battery", "Charger", "Antenna", "Belt Clip", "Carrying Case", "Earpiece/Headset",
                   "Cable", "Connector", "Power Supply", "Installation", "Other")
AccessoryUnit = Literal["Nos", "Mtrs"]

_PRICE = dict(ge=0, max_digits=12, decimal_places=2)


class AccessoryCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    code: str = Field(min_length=1, max_length=60, pattern=r"^[A-Za-z0-9][A-Za-z0-9 ._/-]*$")
    name: str = Field(min_length=1, max_length=255)
    accessory_type: AccessoryType
    brand: str = Field(default="Generic", min_length=1, max_length=100)
    unit: AccessoryUnit = "Nos"
    sale_price: Decimal | None = Field(default=None, **_PRICE)
    rental_price: Decimal | None = Field(default=None, **_PRICE)
    hsn_code: str | None = Field(default=None, max_length=20)
    sac_code: str | None = Field(default=None, max_length=20)
    inclusion_label: str | None = Field(default=None, max_length=100)
    description: str | None = None


class AccessoryUpdate(BaseModel):
    """The code is the import/export key and never changes."""
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=255)
    accessory_type: AccessoryType | None = None
    brand: str | None = Field(default=None, min_length=1, max_length=100)
    unit: AccessoryUnit | None = None
    sale_price: Decimal | None = Field(default=None, **_PRICE)
    rental_price: Decimal | None = Field(default=None, **_PRICE)
    hsn_code: str | None = Field(default=None, max_length=20)
    sac_code: str | None = Field(default=None, max_length=20)
    inclusion_label: str | None = Field(default=None, max_length=100)
    description: str | None = None


class AccessoryPage(BaseModel):
    items: list[ProductResponse]
    total: int
    page: int
    page_size: int


class AccessoryBrief(BaseModel):
    product_id: str
    product_code: str
    name: str
    accessory_type: str | None = None
    inclusion_label: str | None = None
    unit: str | None = None
    sale_price: float | None = None
    rental_price: float | None = None
    hsn_code: str | None = None
    sac_code: str | None = None
    active: bool


class CompatibilityUpdate(BaseModel):
    accessory_ids: list[str] = Field(default_factory=list, max_length=500)


class CompatibilityResponse(BaseModel):
    model_product_id: str
    verified: bool
    accessories: list[AccessoryBrief]


class SlotIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    slot_type: AccessoryType
    label: str = Field(min_length=1, max_length=100)
    default_accessory_id: str | None = None
    qty: Decimal = Field(default=Decimal("1"), gt=0, max_digits=16, decimal_places=3)


class StandardSetUpdate(BaseModel):
    slots: list[SlotIn] = Field(default_factory=list, max_length=20)


class SlotOut(BaseModel):
    slot_id: str
    position: int
    slot_type: str
    label: str
    qty: float
    default_accessory: AccessoryBrief | None = None


class StandardSetResponse(BaseModel):
    model_product_id: str
    slots: list[SlotOut]
    inclusions_text: str


class KitItemIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    product_id: str = Field(min_length=1)
    qty_per_unit: Decimal = Field(gt=0, max_digits=16, decimal_places=3)
    unit: str | None = Field(default=None, max_length=30)


class KitCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=150)
    applies_product_id: str | None = None
    applies_category_id: str | None = None
    target_sale_type: QuotationCategory = "Outright Sale"
    part_title: str = Field(default="Outright offer for accessories of Public Mobile Radio Trunking System",
                            min_length=1, max_length=255)
    default_remark: str | None = Field(default=None, max_length=1000)
    items: list[KitItemIn] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def _one_target(self):
        if bool(self.applies_product_id) == bool(self.applies_category_id):
            raise ValueError("Give exactly one of applies_product_id or applies_category_id")
        return self


class KitUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=150)
    applies_product_id: str | None = None
    applies_category_id: str | None = None
    target_sale_type: QuotationCategory | None = None
    part_title: str | None = Field(default=None, min_length=1, max_length=255)
    default_remark: str | None = Field(default=None, max_length=1000)
    items: list[KitItemIn] | None = Field(default=None, min_length=1, max_length=50)


class KitItemOut(BaseModel):
    kit_item_id: str
    product_id: str
    product_code: str | None = None
    name: str | None = None
    qty_per_unit: float
    unit: str
    position: int
    hsn_code: str | None = None
    sac_code: str | None = None
    sale_price: float | None = None
    rental_price: float | None = None
    active: bool


class KitResponse(BaseModel):
    kit_id: str
    name: str
    applies_product_id: str | None = None
    applies_product: str | None = None
    applies_category_id: str | None = None
    applies_category: str | None = None
    target_sale_type: str
    part_title: str
    default_remark: str | None = None
    active: bool
    items: list[KitItemOut]
    created_at: datetime | None = None
    updated_at: datetime | None = None


class KitExpandRequest(BaseModel):
    units: Decimal = Field(gt=0, max_digits=16, decimal_places=3)
    link_key: str | None = Field(default=None, max_length=64)


class KitLine(BaseModel):
    description: str
    product_id: str
    product_code: str | None = None
    quantity: float
    unit: str
    rate: float | None = None
    hsn_code: str | None = None
    sac_code: str | None = None
    remark: str | None = None
    origin: dict


class KitExpansion(BaseModel):
    kit_id: str
    kit_name: str
    target_sale_type: str
    part_title: str
    units: float
    lines: list[KitLine]
    skipped: list[str]


class QuoteOptionSlot(BaseModel):
    slot_id: str
    position: int
    slot_type: str
    label: str
    qty: float
    default: AccessoryBrief | None = None
    options: list[AccessoryBrief]


class QuoteOptionKit(BaseModel):
    kit_id: str
    name: str
    target_sale_type: str
    part_title: str


class QuoteOptions(BaseModel):
    product_id: str
    verified: bool
    slots: list[QuoteOptionSlot]
    extras: list[AccessoryBrief]
    kits: list[QuoteOptionKit]
    inclusions_text: str


class MasterHistoryEntry(BaseModel):
    event_id: str
    entity: str
    entity_id: str
    action: str
    actor_id: str
    actor_name: str | None = None
    occurred_at: datetime
    before_data: dict | list | None = None
    after_data: dict | list | None = None


class LinkImportRow(BaseModel):
    row: int
    status: Literal["create", "exists", "error"]
    model_code: str | None = None
    accessory_code: str | None = None
    errors: list[str] = []


class LinkImportResult(BaseModel):
    dry_run: bool
    saved: bool
    summary: dict[str, int]
    rows: list[LinkImportRow]


class AccessoryImportRow(BaseModel):
    row: int
    status: Literal["create", "update", "error"]
    code: str | None = None
    name: str | None = None
    errors: list[str] = []


class AccessoryImportResult(BaseModel):
    dry_run: bool
    saved: bool
    summary: dict[str, int]
    rows: list[AccessoryImportRow]
