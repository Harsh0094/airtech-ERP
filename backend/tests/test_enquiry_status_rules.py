"""Unit tests (no database) for enquiry status automation and history
(docs/DESIGN_DECISIONS.md DD-001, DD-002, DD-003) and the quotation
revision-family lookup in quotations/service.py _fetch."""
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app.modules.enquiries import service as enquiry_service
from app.modules.enquiries.service import ALLOWED_STATUS_TRANSITIONS, AUTO_STATUS_RULES
from app.modules.quotations import service as quotation_service
from app.modules.sales_orders import service as order_service
from app.modules.sales_orders.schemas import PurchaseDocumentCreate, SorCreate, SorReview
from tests.conftest import FakeDB, FakeResult

ENQ = "11111111-1111-1111-1111-111111111111"
ACTOR = {"user_id": "00000000-0000-0000-0000-000000000001", "role": "Sales Manager"}
DELIVERY = {"delivery_date": date.today() + timedelta(days=7), "delivery_address": "Site, Pune"}


class ScalarResult(FakeResult):
    def __init__(self, value, rows=None):
        super().__init__(rows)
        self.value = value

    def scalar_one(self):
        return self.value

    def scalar_one_or_none(self):
        return self.value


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
# Rules (DD-001, DD-002)
# ---------------------------------------------------------------------------

def test_every_rule_is_an_allowed_transition():
    for event, (sources, target) in AUTO_STATUS_RULES.items():
        assert sources, event
        for source in sources:
            assert target in ALLOWED_STATUS_TRANSITIONS[source], (event, source)


def test_order_rejected_can_move_to_order_requested():
    # DD-002 (amended): a new SOR after a rejection. Also allowed as a manual change.
    assert "Order Requested" in ALLOWED_STATUS_TRANSITIONS["Order Rejected – Sales Follow-up"]


def test_rule_table_matches_design_decisions():
    assert set(AUTO_STATUS_RULES["quotation_created"][0]) == {
        "New", "On Hold", "Order Rejected – Sales Follow-up"}
    assert AUTO_STATUS_RULES["sor_created"] == (("PO Sent", "Order Rejected – Sales Follow-up"), "Order Requested")
    assert AUTO_STATUS_RULES["sor_approved"] == (("Order Requested",), "Won")
    assert AUTO_STATUS_RULES["sor_rejected"] == (("Order Requested",), "Order Rejected – Sales Follow-up")


# ---------------------------------------------------------------------------
# sync_enquiry_status: writes status, won_at flag and one history row
# ---------------------------------------------------------------------------

class StatusDB(FakeDB):
    def __init__(self, current_status):
        super().__init__()
        self.current_status = current_status

    def execute(self, statement, params=None):
        super().execute(statement, params)
        if "SELECT status FROM sales_enquiries" in str(statement):
            return ScalarResult(self.current_status)
        return FakeResult()

    def updates(self):
        return [params for sql, params in self.statements if "UPDATE sales_enquiries" in sql]

    def history(self):
        return [params for sql, params in self.statements if "INSERT INTO sales_enquiry_status_history" in sql]


@pytest.mark.parametrize("event,current,target", [
    ("quotation_created", "New", "Quotation in Progress"),
    ("quotation_created", "On Hold", "Quotation in Progress"),
    ("quotation_created", "Order Rejected – Sales Follow-up", "Quotation in Progress"),
    ("sor_created", "PO Sent", "Order Requested"),
    ("sor_created", "Order Rejected – Sales Follow-up", "Order Requested"),
    ("sor_approved", "Order Requested", "Won"),
    ("sor_rejected", "Order Requested", "Order Rejected – Sales Follow-up"),
])
def test_sync_applies_rule_and_records_history(event, current, target):
    db = StatusDB(current)
    assert enquiry_service.sync_enquiry_status(db, ENQ, event, ACTOR, "why") == target
    assert db.updates() == [{"new_status": target, "is_won": target == "Won", "enquiry_id": ENQ}]
    [row] = db.history()
    assert {k: row[k] for k in ("enquiry_id", "previous", "new", "actor", "reason", "source")} == {
        "enquiry_id": ENQ, "previous": current, "new": target, "actor": ACTOR["user_id"],
        "reason": "why", "source": event}
    assert db.commits == 0  # the caller commits, in the same transaction as its action


@pytest.mark.parametrize("event,current", [
    ("quotation_created", "Quotation Sent"),
    ("quotation_created", "Won"),
    ("purchase_document_registered", "On Hold"),
    ("sor_approved", "Order Rejected – Sales Follow-up"),
    ("sor_rejected", "Won"),
    ("sor_created", "Customer Confirmed"),
])
def test_sync_leaves_other_statuses_alone(event, current):
    db = StatusDB(current)
    assert enquiry_service.sync_enquiry_status(db, ENQ, event, ACTOR) is None
    assert db.updates() == [] and db.history() == []


def test_manual_status_change_records_reason_and_won_date():
    class ManualDB(FakeDB):
        def execute(self, statement, params=None):
            super().execute(statement, params)
            if "FROM sales_enquiries" in str(statement) and "SELECT *" in str(statement):
                return FakeResult([SimpleNamespace(status="Order Requested")])
            return FakeResult()

    db = ManualDB()
    _, error = enquiry_service.update_enquiry_status(db, ENQ, "Won", ACTOR, "Customer confirmed on call")
    assert error is None
    [update] = [p for sql, p in db.statements if "UPDATE sales_enquiries" in sql]
    assert update["is_won"] is True
    [row] = [p for sql, p in db.statements if "INSERT INTO sales_enquiry_status_history" in sql]
    assert (row["previous"], row["new"], row["reason"], row["source"]) == (
        "Order Requested", "Won", "Customer confirmed on call", "manual")
    assert db.commits == 1


# ---------------------------------------------------------------------------
# Callers fire the right event
# ---------------------------------------------------------------------------

class OrderDB(FakeDB):
    """Serves an accessible enquiry, a PO/WO and a pending SOR."""

    PO = "22222222-2222-2222-2222-222222222222"
    QUOTE = "33333333-3333-3333-3333-333333333333"  # the PO/WO's quotation

    def __init__(self):
        super().__init__()
        self.records = {
            self.PO: {"record_id": self.PO, "record_type": "purchase_document", "status": "Registered",
                      "payload": {"enquiry_id": ENQ, "quotation_id": self.QUOTE}},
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
        if "FROM quotations" in sql and params.get("id") == self.QUOTE:
            return FakeResult([{"quotation_id": self.QUOTE, "quotation_number": "QT-1", "enquiry_id": ENQ}])
        if "nextval('sales_sor_number_seq')" in sql:
            return ScalarResult("SOR-2026-000002")
        return FakeResult()


@pytest.fixture
def fired(monkeypatch):
    events = []
    fake = lambda db, enquiry_id, event, actor, reason=None: events.append((event, reason))
    monkeypatch.setattr(order_service, "sync_enquiry_status", fake)
    monkeypatch.setattr(quotation_service, "sync_enquiry_status", fake)
    return events


def test_purchase_document_registration_fires_event(fired):
    db = OrderDB()
    order_service.register_purchase_document(db, PurchaseDocumentCreate(
        enquiry_id=ENQ, document_type="PO", document_number="PO-1"), ACTOR)
    assert fired == [("purchase_document_registered", "PO PO-1 registered")]
    assert db.commits == 1


def test_sor_creation_fires_event(fired):
    order_service.create_sor(OrderDB(), SorCreate(
        enquiry_id=ENQ, purchase_document_id=OrderDB.PO, quotation_id="33333333-3333-3333-3333-333333333333",
        items=[{"description": "Set", "quantity": 1, "rate": 1}], **DELIVERY), ACTOR)
    assert fired == [("sor_created", "SOR SOR-2026-000002 created")]


@pytest.mark.parametrize("review,expected", [
    ({"decision": "Approved"}, ("sor_approved", "SOR SOR-2026-000001 approved")),
    ({"decision": "Rejected", "rejection_category": "Pricing", "remarks": "Rate mismatch",
      "affected_items": ["Set"]}, ("sor_rejected", "SOR SOR-2026-000001 rejected (Pricing): Rate mismatch")),
])
def test_sor_review_fires_event(fired, review, expected):
    order_service.review_sor(OrderDB(), "sor1", SorReview(**review), ACTOR)
    assert fired == [expected]


class LostReopenDB(FakeDB):
    def __init__(self, status):
        super().__init__()
        self.enquiry = SimpleNamespace(status=status, assigned_to_user_id=None, assigned_to_name=None,
                                       enquiry_number="ENQ-1")

    def execute(self, statement, params=None):
        super().execute(statement, params)
        sql = str(statement)
        if "SELECT *" in sql and "FROM sales_enquiries" in sql:
            return FakeResult([self.enquiry])
        if "UPDATE sales_enquiries" in sql and "RETURNING" in sql:
            return FakeResult([{"lost_at": "2026-12-01T00:00:00+00:00"}])
        return FakeResult()

    def history(self):
        return [(p["previous"], p["new"], p["reason"], p["source"]) for sql, p in self.statements
                if "INSERT INTO sales_enquiry_status_history" in sql]


def test_mark_lost_and_reopen_record_history():
    db = LostReopenDB("Quotation Sent")
    _, error = enquiry_service.mark_enquiry_lost(db, ENQ, "Price Too High", "Competitor 10% cheaper",
                                                 "Customer chose competitor", ACTOR)
    assert error is None
    assert db.history() == [("Quotation Sent", "Lost", "Price Too High: Competitor 10% cheaper", "marked_lost")]

    db = LostReopenDB("Lost")
    _, error = enquiry_service.reopen_enquiry(db, ENQ, "Customer came back", ACTOR, "Leave Unassigned")
    assert error is None
    assert db.history() == [("Lost", "New", "Customer came back", "reopened")]


def test_resubmitted_sor_names_the_rejected_one(fired):
    db = OrderDB()
    rejected = "44444444-4444-4444-4444-444444444444"
    db.records[rejected] = {"record_id": rejected, "record_type": "sor", "status": "Rejected",
                            "payload": {"enquiry_id": ENQ, "sor_number": "SOR-2026-000001"}}
    order_service.create_sor(db, SorCreate(
        enquiry_id=ENQ, purchase_document_id=OrderDB.PO, quotation_id="33333333-3333-3333-3333-333333333333",
        previous_sor_id=rejected, items=[{"description": "Set", "quantity": 1, "rate": 1}], **DELIVERY), ACTOR)
    assert fired == [("sor_created", "SOR SOR-2026-000002 created, replacing rejected SOR SOR-2026-000001")]
