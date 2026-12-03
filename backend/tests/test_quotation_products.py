"""Phase 2: quotation lines linked to the product master (product_id)."""
import pytest
from fastapi import HTTPException

from app.modules.quotations import service as quotation_service
from app.modules.quotations.schemas import QuotationDraftUpdate, QuotationItemIn
from tests.conftest import FakeDB, FakeResult

QID = "c3000000-0000-4000-8000-000000000001"
PRODUCT = "b2000000-0000-4000-8000-000000000001"
OTHER = "b2000000-0000-4000-8000-000000000002"
SALES = {"user_id": "00000000-0000-0000-0000-000000000001", "role": "Sales", "name": "S"}


class ProductsDB(FakeDB):
    """Knows which product ids exist."""

    def __init__(self, known=(PRODUCT,)):
        super().__init__()
        self.known = set(known)

    def execute(self, statement, params=None):
        sql, params = str(statement), params or {}
        self.statements.append((sql, params))
        if "FROM products WHERE" in sql:
            return FakeResult([{"product_id": i} for i in params["ids"] if i in self.known])
        return FakeResult()

    def item_inserts(self):
        return [p for s, p in self.statements if "INSERT INTO quotation_items" in s]


def item(**extra):
    return {"description": "Kenwood K90T", "quantity": "2", "rate": "100", **extra}


def test_item_schema_accepts_optional_product_id():
    assert QuotationItemIn(**item()).product_id is None
    assert str(QuotationItemIn(**item(product_id=PRODUCT)).product_id) == PRODUCT
    with pytest.raises(ValueError):
        QuotationItemIn(**item(product_id="not-a-uuid"))


def test_insert_items_writes_product_id_and_keeps_free_text_lines():
    db = ProductsDB()
    quotation_service._insert_items(db, QID, [QuotationItemIn(**item(product_id=PRODUCT)), QuotationItemIn(**item())])
    first, second = db.item_inserts()
    sql = next(s for s, _ in db.statements if "INSERT INTO quotation_items" in s)
    assert ":product_id" in sql
    assert first["product_id"] == PRODUCT and second["product_id"] is None


def test_revision_copy_keeps_product_id():
    # Revisions pass the stored rows (dicts from SELECT *, product_id as a UUID object).
    from uuid import UUID
    db = ProductsDB()
    stored = {**item(product_id=UUID(PRODUCT)), "item_id": "x", "quotation_id": "old", "line_total": 200,
              "product_code": None, "unit": "Nos", "rate_unit": None, "duration": 1, "payment_terms": None,
              "billing_terms": None, "position": 1}
    quotation_service._insert_items(db, QID, [stored, {**stored, "product_id": None}])
    assert [p["product_id"] for p in db.item_inserts()] == [PRODUCT, None]


def test_check_products_rejects_unknown_ids():
    db = ProductsDB()
    quotation_service._check_products(db, [item(product_id=PRODUCT), item()])
    with pytest.raises(HTTPException) as exc:
        quotation_service._check_products(db, [item(product_id=PRODUCT), item(product_id=OTHER)])
    assert exc.value.status_code == 422 and OTHER in exc.value.detail


def test_check_products_skips_query_for_free_text_only():
    db = ProductsDB()
    quotation_service._check_products(db, [item(), item(product_id=None)])
    assert db.statements == []


def _draft():
    return {"quotation_id": QID, "quotation_number": "QT-1", "enquiry_id": "e", "status": "Draft",
            "approval_status": "Not Submitted", "approval_history": [], "is_latest_revision": True,
            "items": [], "freight": 0, "tax_percent": 18, "security_deposit": 0}


def _edit(db, monkeypatch, items):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: _draft())
    monkeypatch.setattr(quotation_service, "_fetch", lambda db, qid: _draft())
    return quotation_service.update_draft(db, QID, QuotationDraftUpdate(items=items), SALES)


def test_draft_edit_saves_product_id(monkeypatch):
    db = ProductsDB()
    _edit(db, monkeypatch, [item(product_id=PRODUCT), item()])
    assert [p["product_id"] for p in db.item_inserts()] == [PRODUCT, None]
    assert db.commits == 1


def test_draft_edit_with_unknown_product_writes_nothing(monkeypatch):
    db = ProductsDB()
    with pytest.raises(HTTPException) as exc:
        _edit(db, monkeypatch, [item(product_id=OTHER)])
    assert exc.value.status_code == 422
    assert not any("quotation_items" in s for s, _ in db.statements) and db.commits == 0
