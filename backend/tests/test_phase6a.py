"""Phase 6a: Indian amounts in the PDF, the multi-part intro line and the closing-block sender."""
import pytest

from app.modules.quotations import pdf_service
from app.modules.quotations import service as quotation_service
from app.modules.quotations.schemas import QuotationDraftUpdate
from tests.conftest import FakeDB, FakeResult
from tests.test_quotation_parts import _draft, _stored_part, OUTRIGHT, PART_A
from tests.test_quotation_pdf_parts import _two_part_quote
from tests.test_quotation_scope import ScopeDB, _pdf_quote, _rendered_html


# ---------------------------------------------------------------------------
# 1. Indian number format
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("value, expected", [
    (0, "0.00"), (None, "0.00"), (999, "999.00"), (1000, "1,000.00"), (43950, "43,950.00"),
    (187200, "1,87,200.00"), ("110448", "1,10,448.00"), (123456789.5, "12,34,56,789.50"),
    (1000000, "10,00,000.00"), (-187200, "-1,87,200.00"), (0.005, "0.01"),
])
def test_amounts_use_the_indian_grouping(value, expected):
    assert pdf_service.format_money(value) == expected


def test_pdf_totals_print_in_indian_format(monkeypatch):
    html = _rendered_html(monkeypatch, _two_part_quote())
    assert "1,10,448.00" in html and "110,448.00" not in html.replace("1,10,448.00", "")


# ---------------------------------------------------------------------------
# 2. Multi-part intro
# ---------------------------------------------------------------------------

INTRO = "Further in continuation to your requirement, we are pleased to quote for:"


def test_multi_part_letter_introduces_the_part_list(monkeypatch):
    html = " ".join(_rendered_html(monkeypatch, _two_part_quote()).split())
    assert INTRO in html
    assert html.index(INTRO) < html.index('<ul class="part-index">') < html.index("Part A:</strong>")


def test_single_part_letter_has_no_intro_line(monkeypatch):
    assert INTRO not in _rendered_html(monkeypatch, _pdf_quote([]))


# ---------------------------------------------------------------------------
# 4. Sender = creator of the quotation (or revision), fallback enquiry owner
# ---------------------------------------------------------------------------

CREATOR = {"user_id": "00000000-0000-0000-0000-000000000009", "role": "Sales", "name": "Prince Bajwa",
           "mobile": "8108100693", "tel": None}
MANAGER = {"user_id": "00000000-0000-0000-0000-000000000005", "role": "Sales Manager", "name": "Manager",
           "mobile": "9999999999", "tel": "+91 22 0000"}


def _save_as(monkeypatch, user):
    old = _draft([_stored_part(PART_A, 1, OUTRIGHT)])
    payload = QuotationDraftUpdate(parts=[{"part_id": PART_A, **{k: v for k, v in OUTRIGHT.items()
                                                                  if k != "terms"}}])
    db = ScopeDB()
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: old)
    quotation_service.update_draft(db, old["quotation_id"], payload, user)
    [(sql, params)] = [(s, p) for s, p in db.statements if ":saver_id" in s]
    return sql, params


def test_draft_save_by_the_creator_refreshes_the_sender(monkeypatch):
    sql, params = _save_as(monkeypatch, CREATOR)
    assert params["saver_id"] == CREATOR["user_id"]
    assert (params["sender_name"], params["sender_mobile"], params["sender_tel"]) == (
        "Prince Bajwa", "8108100693", None)
    # The new values apply only when the saver created the quotation (or the revision).
    assert "sender_name=CASE WHEN CAST(created_by_user_id AS TEXT)=:saver_id" in sql


def test_draft_save_by_a_manager_keeps_the_sender(monkeypatch):
    sql, params = _save_as(monkeypatch, MANAGER)
    assert params["saver_id"] == MANAGER["user_id"]
    for column in ("sender_name", "sender_mobile", "sender_tel"):
        assert f"ELSE {column} END" in sql


class OwnerDB(FakeDB):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner

    def execute(self, statement, params=None):
        sql = str(statement)
        self.statements.append((sql, params or {}))
        if "FROM users WHERE user_id" in sql:
            return FakeResult([self.owner] if self.owner else [])
        return FakeResult()


OWNER = {"name": "Enquiry Owner", "mobile": "9000000001", "tel": "+91 22 1111"}
ENQUIRY = {"assigned_to_user_id": "00000000-0000-0000-0000-000000000007"}


def test_sender_snapshot_wins_over_the_enquiry_owner():
    q = {"sender_name": "Prince Bajwa", "sender_mobile": "8108100693", "sender_tel": ""}
    assert quotation_service.resolved_sender(OwnerDB(OWNER), q, ENQUIRY) == {
        "sender_name": "Prince Bajwa", "sender_mobile": "8108100693", "sender_tel": None}


def test_quotation_without_sender_falls_back_to_the_enquiry_owner():
    q = {"sender_name": None, "created_by_name": "Creator"}
    assert quotation_service.resolved_sender(OwnerDB(OWNER), q, ENQUIRY) == {
        "sender_name": "Enquiry Owner", "sender_mobile": "9000000001", "sender_tel": "+91 22 1111"}


def test_no_owner_falls_back_to_the_creator_name():
    q = {"sender_name": None, "created_by_name": "Creator"}
    assert quotation_service.resolved_sender(OwnerDB(None), q, {})["sender_name"] == "Creator"


def test_email_draft_without_snapshot_uses_the_enquiry_owner(monkeypatch):
    monkeypatch.setattr(quotation_service, "_enquiry_row", lambda db, eid: {"email": "c@x.test", **ENQUIRY})
    q = {"enquiry_id": "e", "subject": "S", "requirement": "radios", "attendees": [], "quotation_number": "QT-1",
         "sender_name": None}
    body = quotation_service.email_draft_defaults(OwnerDB(OWNER), q, {"name": "Someone Else"})["body"]
    assert body.endswith("Enquiry Owner\nMob. No: 9000000001\nTel No. +91 22 1111")


def test_closing_block_omits_missing_mobile_and_tel(monkeypatch):
    quote = {**_pdf_quote([]), "sender_name": "Prince Bajwa", "sender_mobile": "", "sender_tel": ""}
    closing = _rendered_html(monkeypatch, quote).split('<section class="closing">', 1)[1]
    assert "<strong>Prince Bajwa</strong>" in closing
    assert "Mob. No" not in closing and "Tel No." not in closing


def test_closing_block_shows_mobile_only_when_tel_missing(monkeypatch):
    quote = {**_pdf_quote([]), "sender_name": "Prince Bajwa", "sender_mobile": "8108100693", "sender_tel": ""}
    closing = _rendered_html(monkeypatch, quote).split('<section class="closing">', 1)[1]
    assert "Mob. No: 8108100693" in closing and "Tel No." not in closing
