"""QA round 1, step 1 (DD-017): BUG-01 "Ready to send" + "Mark as sent", BUG-03 mobile
"digits only" message, BUG-04 line category rebuilt from the product."""
import json
from datetime import datetime, timezone

import pytest

from app.modules.enquiries import contact
from app.modules.quotations import service as quotation_service
from tests.conftest import FakeDB, FakeResult
from tests.test_quotation_send import API, QID, _quote, _sent_updates, pdf_calls  # noqa: F401

DRAFT = {"kind": "outlook_draft", "to": ["joshi@example.com", "ops@example.com"], "cc": [],
         "follow_up_at": "2026-12-10T05:30:00+00:00", "pdf_mode": "per_part",
         "attachments": ["Quotation_QT-1_Part-A_Rental.pdf", "Quotation_QT-1_Part-B_CAMC.pdf"]}


class DraftDB(FakeDB):
    """Answers the pending-draft lookup with one history row."""

    def __init__(self, row=None):
        super().__init__()
        self.row = row

    def execute(self, statement, params=None):
        sql = str(statement)
        self.statements.append((sql, params or {}))
        if "FROM quotation_status_history" in sql and "changes->>'kind'" in sql and self.row:
            return FakeResult([self.row])
        return FakeResult()


def _draft_row(status="Pending Approval", changes=DRAFT):
    return {"changes": json.dumps(changes), "changed_at": datetime(2026, 12, 4, 6, tzinfo=timezone.utc),
            "new_status": status}


def _use(db):
    from app.db.session import get_db
    from app.main import app
    app.dependency_overrides[get_db] = lambda: db


def _history_rows(db):
    return [p for s, p in db.statements if "INSERT INTO quotation_status_history" in s]


# BUG-01 ---------------------------------------------------------------------------------

def test_mark_email_sent_records_sent_with_the_draft_attachments(client_as, monkeypatch, pdf_calls):
    synced = []
    monkeypatch.setattr(quotation_service, "sync_enquiry_status", lambda *a, **k: synced.append(a[2]))
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: _quote())
    client = client_as("Sales Manager")
    db = DraftDB(_draft_row())
    _use(db)
    response = client.post(f"{API}/quotations/{QID}/mark-email-sent", json={})
    assert response.status_code == 200, response.text
    (update,) = _sent_updates(db)
    assert update["channel"] == "Email" and update["recipient"] == "joshi@example.com; ops@example.com"
    assert update["pdf_mode"] == "per_part"
    assert update["follow"] == datetime(2026, 12, 10, 5, 30, tzinfo=timezone.utc)
    assert isinstance(update["sent"], datetime)
    sent_row = _history_rows(db)[-1]
    assert sent_row["old"] == "Pending Approval" and sent_row["new"] == "Sent"
    assert json.loads(sent_row["changes"]) == {"pdf_mode": "per_part", "attachments": DRAFT["attachments"]}
    # The enquiry follows only the real send, and a follow-up is scheduled.
    assert synced == ["quotation_sent"]
    assert [p for s, p in db.statements if "INSERT INTO sales_activities" in s]


def test_mark_email_sent_takes_a_new_follow_up_time(client_as, monkeypatch, pdf_calls):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: _quote("Under Negotiation"))
    client = client_as("Admin")
    db = DraftDB(_draft_row("Under Negotiation"))
    _use(db)
    response = client.post(f"{API}/quotations/{QID}/mark-email-sent",
                           json={"follow_up_at": "2026-12-12T06:00:00+00:00"})
    assert response.status_code == 200, response.text
    assert _sent_updates(db)[0]["follow"] == datetime(2026, 12, 12, 6, tzinfo=timezone.utc)


def test_mark_email_sent_needs_a_draft(client_as, fake_db, monkeypatch, pdf_calls):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: _quote())
    response = client_as("Admin").post(f"{API}/quotations/{QID}/mark-email-sent", json={})
    assert response.status_code == 409 and "Outlook draft" in response.text
    assert _sent_updates(fake_db) == [] and fake_db.commits == 0


def test_a_draft_from_before_the_last_status_change_does_not_count(monkeypatch):
    # The latest status-changing row is newer than any draft: the lookup returns that row.
    db = DraftDB({"changes": None, "changed_at": datetime.now(timezone.utc), "new_status": "Pending Approval"})
    assert quotation_service.pending_outlook_draft(db, _quote()) is None
    # A draft made while the quotation had another status is ignored too.
    assert quotation_service.pending_outlook_draft(DraftDB(_draft_row("Under Negotiation")), _quote()) is None


@pytest.mark.parametrize("status, approval", [("Draft", None), ("Pending Approval", "Pending"), ("Sent", "Approved")])
def test_mark_email_sent_keeps_the_send_rules(client_as, monkeypatch, pdf_calls, status, approval):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: _quote(status, approval))
    client = client_as("Admin")
    db = DraftDB(_draft_row(status))
    _use(db)
    assert client.post(f"{API}/quotations/{QID}/mark-email-sent", json={}).status_code == 409
    assert _sent_updates(db) == []


def test_mark_email_sent_rejects_a_naive_time(client_as):
    response = client_as("Admin").post(f"{API}/quotations/{QID}/mark-email-sent",
                                       json={"follow_up_at": "2026-12-12T06:00:00"})
    assert response.status_code == 422


def test_mark_email_sent_hidden_from_other_sales(client_as, fake_db):
    assert client_as("Sales").post(f"{API}/quotations/{QID}/mark-email-sent", json={}).status_code == 404


@pytest.mark.parametrize("role", ["Order / Store", "Store Team", "Accounts", "Store Manager"])
def test_mark_email_sent_forbidden_for_other_roles(client_as, role):
    assert client_as(role).post(f"{API}/quotations/{QID}/mark-email-sent", json={}).status_code == 403


def test_present_quotation_shows_the_pending_draft(monkeypatch):
    monkeypatch.setattr(quotation_service.letter, "attendee_names", lambda db, ids: [])
    out = quotation_service.present_quotation(DraftDB(_draft_row()), _quote())
    assert out["outlook_draft"]["to"] == DRAFT["to"]
    assert out["outlook_draft"]["attachments"] == DRAFT["attachments"]
    assert quotation_service.present_quotation(FakeDB(), _quote())["outlook_draft"] is None


# BUG-03 ---------------------------------------------------------------------------------

@pytest.mark.parametrize("value", ["", "   ", "-", "( )", " - - "])
def test_mobile_made_only_of_separators_counts_as_blank(value):
    assert contact.clean_mobile(value, "+91") is None


@pytest.mark.parametrize("value", ["abc", "98200abcde", "+919820000000"])
def test_digits_only_message_only_for_real_other_characters(value):
    with pytest.raises(ValueError, match="digits only"):
        contact.clean_mobile(value, "+91")


# BUG-04 ---------------------------------------------------------------------------------

CAT = "c1000000-0000-4000-8000-000000000001"
PROD = "p1000000-0000-4000-8000-000000000001"


class QuoteDB(FakeDB):
    def __init__(self):
        super().__init__()
        self.item_sql = None

    def execute(self, statement, params=None):
        sql = str(statement)
        self.statements.append((sql, params or {}))
        if sql.startswith("SELECT * FROM quotations WHERE"):
            return FakeResult([{"quotation_id": QID, "quotation_number": "QT-1", "revision": 1,
                                "status": "Draft", "category": "Rental"}])
        if "FROM quotation_items qi" in sql:
            self.item_sql = sql
            return FakeResult([
                {"item_id": "i1", "position": 1, "product_id": PROD, "category_id": CAT,
                 "category_name": "Walkie-talkie", "description": "Radio", "quantity": 2},
                {"item_id": "i2", "position": 2, "product_id": None, "category_id": None,
                 "category_name": None, "description": "Free text", "quantity": 1},
            ])
        return FakeResult()


def test_line_category_is_read_from_the_linked_product():
    db = QuoteDB()
    q = quotation_service._fetch(db, QID)
    assert "LEFT JOIN products p" in db.item_sql and "LEFT JOIN product_categories" in db.item_sql
    product_line, free_line = q["items"]
    assert product_line["category_id"] == CAT and product_line["category_name"] == "Walkie-talkie"
    assert free_line["category_id"] is None
    # Parts share the item rows, so the edit form gets the category per part too.
    assert q["parts"][0]["items"][0]["category_id"] == CAT


def test_revision_copy_ignores_the_read_only_category_keys():
    db = FakeDB()
    quotation_service._insert_items(db, QID, [{"description": "Radio", "quantity": 1, "rate": 10, "duration": 1,
                                               "product_id": PROD, "category_id": CAT,
                                               "category_name": "Walkie-talkie"}])
    (sql, params) = db.statements[0]
    assert "category" not in sql.split("VALUES")[0]
    assert params["product_id"] == PROD
