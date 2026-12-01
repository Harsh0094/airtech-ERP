"""Unit tests (no database) for the quotation revision-family lookup and the
automatic enquiry status changes on order events (docs/DESIGN_DECISIONS.md DD-001)."""
import pytest

from app.modules.enquiries.service import ALLOWED_STATUS_TRANSITIONS, ORDER_EVENT_STATUS_SYNC
from app.modules.quotations import service as quotation_service
from app.modules.sales_orders import service as order_service
from app.modules.sales_orders.schemas import PurchaseDocumentCreate, SorCreate, SorReview
from tests.conftest import FakeDB, FakeResult

ENQ = "11111111-1111-1111-1111-111111111111"
ACTOR = {"user_id": "00000000-0000-0000-0000-000000000001", "role": "Sales Manager"}


# ---------------------------------------------------------------------------
# _fetch: revision family lookup strips the -R<n> suffix
# ---------------------------------------------------------------------------

class QuoteDB(FakeDB):
    def __init__(self, number, revision):
        super().__init__()
        self.quote = {"quotation_id": "q1", "quotation_number": number, "revision": revision,
                      "terms_json": [], "scope_json": []}

    def execute(self, statement, params=None):
        super().execute(statement, params)
        sql = str(statement)
        if "FROM quotations WHERE quotation_id" in sql:
            return FakeResult([self.quote])
        if "MAX(revision)" in sql:
            return FakeResult([{"latest_revision": 2}])
        return FakeResult()


@pytest.mark.parametrize("number,revision,latest", [
    ("QT-202612-ABC123", 1, False),
    ("QT-202612-ABC123-R1", 1, False),
    ("QT-202612-ABC123-R2", 2, True),
])
def test_fetch_uses_base_number_for_revision_family(number, revision, latest):
    db = QuoteDB(number, revision)
    quote = quotation_service._fetch(db, "q1")
    family_params = next(params for sql, params in db.statements if "MAX(revision)" in sql)
    assert family_params == {"base": "QT-202612-ABC123", "revision_pattern": "QT-202612-ABC123-R%"}
    assert quote["is_latest_revision"] is latest


# ---------------------------------------------------------------------------
# DD-001: order events advance the enquiry
# ---------------------------------------------------------------------------

def test_sync_rules_are_allowed_transitions():
    for event, (source, target) in ORDER_EVENT_STATUS_SYNC.items():
        assert target in ALLOWED_STATUS_TRANSITIONS[source], event


class OrderDB(FakeDB):
    """Serves an accessible enquiry, a PO/WO and a pending SOR."""

    def __init__(self):
        super().__init__()
        self.records = {
            "po1": {"record_id": "po1", "record_type": "purchase_document", "status": "Registered",
                    "payload": {"enquiry_id": ENQ}},
            "sor1": {"record_id": "sor1", "record_type": "sor", "status": "Pending Review",
                     "payload": {"enquiry_id": ENQ, "sor_number": "SOR-2026-000001", "review_history": []}},
        }

    def execute(self, statement, params=None):
        super().execute(statement, params)
        sql, params = str(statement), params or {}
        if "FROM sales_order_records WHERE record_id" in sql:
            row = self.records.get(params["id"])
            return FakeResult([dict(row)] if row else [])
        if "created_by_user_id,assigned_to_user_id FROM sales_enquiries" in sql:
            return FakeResult([{"created_by_user_id": ACTOR["user_id"], "assigned_to_user_id": None}])
        if "nextval('sales_sor_number_seq')" in sql:
            return ScalarResult("SOR-2026-000002")
        return FakeResult()

    def syncs(self):
        return [(params["source"], params["target"]) for sql, params in self.statements
                if "UPDATE sales_enquiries" in sql]


class ScalarResult(FakeResult):
    def __init__(self, value):
        super().__init__()
        self.value = value

    def scalar_one(self):
        return self.value


def test_purchase_document_registration_moves_enquiry_to_po_sent():
    db = OrderDB()
    order_service.register_purchase_document(db, PurchaseDocumentCreate(
        enquiry_id=ENQ, document_type="PO", document_number="PO-1"), ACTOR)
    assert db.syncs() == [("Customer Confirmed", "PO Sent")]
    assert db.commits == 1


def test_sor_creation_moves_enquiry_to_order_requested():
    db = OrderDB()
    po_id = "22222222-2222-2222-2222-222222222222"
    db.records[po_id] = {**db.records["po1"], "record_id": po_id}
    order_service.create_sor(db, SorCreate(
        enquiry_id=ENQ, purchase_document_id=po_id,
        quotation_id="33333333-3333-3333-3333-333333333333",
        items=[{"description": "Set", "quantity": 1, "rate": 1}]), ACTOR)
    assert db.syncs() == [("PO Sent", "Order Requested")]


@pytest.mark.parametrize("review,expected", [
    ({"decision": "Approved"}, [("Order Requested", "Won")]),
    ({"decision": "Rejected", "rejection_category": "Pricing", "remarks": "Rate mismatch",
      "affected_items": ["Set"]}, []),
])
def test_sor_review_moves_enquiry_to_won_only_on_approval(review, expected):
    db = OrderDB()
    order_service.review_sor(db, "sor1", SorReview(**review), ACTOR)
    assert db.syncs() == expected
