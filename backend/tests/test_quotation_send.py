"""Phase 4 / DD-012: quotation letter body, attendees and the Outlook .eml draft."""
import json
import sys
import types
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from io import BytesIO
from pathlib import Path

import pytest

from app.modules.quotations import letter
from app.modules.quotations import service as quotation_service
from app.modules.quotations.schemas import QuotationCreate, QuotationDraftUpdate
from tests.conftest import FakeDB, FakeResult

API = "/api/v1"
QID = "c4000000-0000-4000-8000-000000000001"
ENQ = "e4000000-0000-4000-8000-000000000001"
U1 = "a4000000-0000-4000-8000-000000000001"
U2 = "a4000000-0000-4000-8000-000000000002"
SALES = {"user_id": "00000000-0000-0000-0000-000000000001", "role": "Sales", "name": "S"}
USERS = {U1: "Ravi Kumar", U2: "Anita Shah"}
PDF = b"%PDF-1.4 fake quotation"


class _Result(FakeResult):
    def __init__(self, rows=None, scalars=None):
        super().__init__(rows)
        self._scalars = scalars or []

    def scalars(self):
        return iter(self._scalars)


class UsersDB(FakeDB):
    """Answers user-name and attendee-existence lookups from USERS, and the enquiry row."""

    def __init__(self, enquiry=None):
        super().__init__()
        self.enquiry = enquiry

    def execute(self, statement, params=None):
        sql, params = str(statement), params or {}
        self.statements.append((sql, params))
        if "FROM users" in sql and "ANY(:ids)" in sql:
            ids = [i for i in params["ids"] if i in USERS]
            return _Result([{"user_id": i, "name": USERS[i]} for i in ids], scalars=ids)
        if "FROM users" in sql:
            return _Result([{"user_id": k, "name": v} for k, v in sorted(USERS.items(), key=lambda kv: kv[1])])
        if "FROM sales_enquiries" in sql and self.enquiry:
            return _Result([self.enquiry])
        return _Result()


ENQUIRY = {"enquiry_id": ENQ, "status": "New", "created_by_user_id": SALES["user_id"],
           "assigned_to_user_id": None, "company_name": "Acme", "contact_person": "Mr. Joshi",
           "email": "joshi@example.com"}


# ---------------------------------------------------------------------------
# Body wording
# ---------------------------------------------------------------------------

def test_body_with_attendees_uses_discussion_wording():
    body = letter.build_body_text("Mr. Joshi", ["Ravi Kumar", "Anita Shah"], "20 walkie-talkies")
    assert body == (
        "Dear Mr. Joshi,\n\nGreetings from Airtech Solutions.\n\n"
        "This is with reference to your discussion with Ravi Kumar and Anita Shah, regarding your "
        "requirement of 20 walkie-talkies.\n\n"
        # DD-014: the thank-you line of the 10-10-2026 formats.
        "We take this opportunity to thank you very much for keeping trust and confidence in our "
        "products and service and giving us an opportunity to participate in your enquiry.\n\n"
        "We have pleasure in quoting for the same as under:"
    )


def test_body_without_attendees_uses_verbal_discussion_and_default_salutation():
    body = letter.build_body_text("", [], "Amplifier")
    assert body.startswith("Dear Sir / Madam,\n\n")
    assert "This is with reference to our verbal discussion, regarding your requirement of Amplifier." in body


def test_three_attendees_are_joined_with_commas_and_and():
    assert letter.join_names(["A", "B", "C"]) == "A, B and C"


def test_email_body_uses_old_template_wording_and_sender():
    body = letter.default_email_body(None, ["Ravi Kumar"], "Radios", "Sam Sales")
    assert body.startswith("Dear Sir / Madam,")
    assert "your discussion with Ravi Kumar, regarding your requirement of Radios." in body
    assert "The quotation for the same is attached herewith for your kind consideration." in body
    assert body.endswith("With Regards,\nAirtech Solutions India Private Limited.\nSam Sales")


def test_text_to_html_escapes_and_keeps_paragraphs():
    html = letter.text_to_html("Dear <b>X</b>,\n\nLine 1\nLine 2")
    assert "&lt;b&gt;X&lt;/b&gt;" in html
    assert html.count("<p ") == 2 and "Line 1<br>Line 2" in html


# ---------------------------------------------------------------------------
# Create / draft edit / revision
# ---------------------------------------------------------------------------

def _create(monkeypatch, **extra):
    db = UsersDB(enquiry=ENQUIRY)
    monkeypatch.setattr(quotation_service, "sync_enquiry_status", lambda *a, **k: None)
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: {"quotation_id": qid})
    payload = QuotationCreate(enquiry_id=ENQ, category="Outright Sale", subject="Radios",
                              items=[{"description": "K90", "quantity": 1, "rate": 10}], **extra)
    quotation_service.create_quotation(db, payload, SALES)
    return next(p for s, p in db.statements if "INSERT INTO quotations" in s)


def test_create_generates_body_from_attendees(monkeypatch):
    params = _create(monkeypatch, attendees=[U2, U1], requirement="20 radios")
    assert json.loads(params["attendees"]) == [U2, U1]
    assert params["body_text"].startswith("Dear Mr. Joshi,")
    assert "your discussion with Anita Shah and Ravi Kumar, regarding your requirement of 20 radios." \
        in params["body_text"]


def test_create_without_requirement_falls_back_to_subject(monkeypatch):
    params = _create(monkeypatch)
    assert json.loads(params["attendees"]) == []
    assert "our verbal discussion, regarding your requirement of Radios." in params["body_text"]


def test_create_stores_edited_body_as_sent(monkeypatch):
    params = _create(monkeypatch, body_text="  Dear Sir,\n\nCustom letter.  ")
    assert params["body_text"] == "Dear Sir,\n\nCustom letter."


def test_create_rejects_unknown_attendee(monkeypatch):
    with pytest.raises(Exception) as exc:
        _create(monkeypatch, attendees=["a4000000-0000-4000-8000-0000000000ff"])
    assert getattr(exc.value, "status_code", None) == 422


def _draft():
    return {"quotation_id": QID, "quotation_number": "QT-1", "enquiry_id": ENQ, "status": "Draft",
            "category": "Rental", "is_latest_revision": True, "validity_days": 30, "tax_type": "GST",
            "items": [{"description": "K90", "product_id": None, "quantity": 2, "unit": "Nos",
                       "rate": 100, "rate_unit": None, "duration": 1}],
            "freight": 0, "tax_percent": 18, "security_deposit": 0, "subtotal": 200,
            "taxable_amount": 200, "tax_amount": 36, "total_amount": 236,
            "terms": [], "payment_terms": None, "billing_terms": None, "master_terms_snapshot": None,
            "attendees": [], "body_text": "Dear Sir,\n\nOld."}


def test_draft_edit_of_attendees_and_body_is_recorded(monkeypatch):
    db = UsersDB()
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: _draft())
    quotation_service.update_draft(db, QID, QuotationDraftUpdate(attendees=[U1], body_text="Dear Sir,\n\nNew."), SALES)
    update = next(p for s, p in db.statements if "attendees=CAST" in s)
    assert json.loads(update["v_attendees"]) == [U1] and update["v_body_text"] == "Dear Sir,\n\nNew."
    (row,) = [p for s, p in db.statements if "INSERT INTO quotation_status_history" in s]
    fields = {c["field"]: c for c in json.loads(row["changes"])}
    assert fields["attendees"]["new"] == [U1]
    assert fields["body_text"]["old"] == "Dear Sir,\n\nOld."


def test_revision_copies_body_and_attendees(monkeypatch):
    sent = {**_draft(), "status": "Sent", "subject": "s", "requirement": None, "scope_clauses": [],
            "attendees": [U1], "body_text": "Dear Sir,\n\nKept."}
    db = UsersDB()
    monkeypatch.setattr(quotation_service, "get_quotation",
                        lambda d, qid: sent if qid == QID else {"quotation_id": qid})
    quotation_service.create_revision(db, QID, SALES, "price")
    params = next(p for s, p in db.statements if "INSERT INTO quotations" in s)
    assert json.loads(params["attendees"]) == [U1] and params["body_text"] == "Dear Sir,\n\nKept."


def test_pdf_adapter_passes_body_paragraphs():
    assert letter.paragraphs("Dear Sir,\r\n\r\nGreetings.\n\n\n") == ["Dear Sir,", "Greetings."]
    template = Path(quotation_service.__file__).with_name("templates") / "quotation.html"
    assert "{% for para in body_paragraphs %}" in template.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# .eml contents
# ---------------------------------------------------------------------------

def _parse(eml):
    return BytesParser(policy=policy.default).parsebytes(eml)


def test_eml_has_headers_html_body_and_pdf_attachment():
    eml = letter.build_eml(["joshi@example.com"], ["boss@example.com", "ops@example.com"], "Quotation for radios",
                           letter.text_to_html("Dear Sir,\n\nAttached."), PDF, "QT-202612-ABC123-R1")
    msg = _parse(eml)
    assert msg["To"] == "joshi@example.com"
    assert msg["Cc"] == "boss@example.com, ops@example.com"
    assert msg["Subject"] == "Quotation for radios"
    assert msg["X-Unsent"] == "1"
    assert msg["From"] is None
    html = msg.get_body(preferencelist=("html",))
    assert "Attached." in html.get_content()
    (attachment,) = list(msg.iter_attachments())
    assert attachment.get_content_type() == "application/pdf"
    assert attachment.get_filename() == "Quotation_QT-202612-ABC123-R1.pdf"
    assert attachment.get_payload(decode=True) == PDF


def test_eml_without_cc_has_no_cc_header():
    assert _parse(letter.build_eml(["a@b.test"], [], "S", "<p>x</p>", PDF, "QT-1"))["Cc"] is None


# ---------------------------------------------------------------------------
# POST /quotations/{id}/outlook-draft
# ---------------------------------------------------------------------------

DRAFT_REQUEST = {"to": ["joshi@example.com"], "cc": ["boss@example.com"], "subject": "Quotation for radios",
                 "body": "Dear Sir,\n\nPlease find attached.",
                 "follow_up_at": "2026-12-10T05:30:00+00:00"}


def _quote(status="Pending Approval", approval_status="Approved"):
    return {"quotation_id": QID, "quotation_number": "QT-1", "enquiry_id": ENQ, "status": status,
            "approval_status": approval_status, "approval_history": [], "subject": "Quotation for radios",
            "requirement": "20 radios", "attendees": [], "contact_person": "Mr. Joshi"}


@pytest.fixture
def pdf_calls(monkeypatch):
    calls = []

    def generate(quotation_id):
        calls.append(quotation_id)
        return BytesIO(PDF)

    def generate_parts(quotation_id, quote):
        # DD-016 rule 8: one fake PDF per part, named like the real adapter.
        from app.modules.quotations import letter as letter_helpers
        calls.append(("parts", quotation_id))
        return [(letter_helpers.part_attachment_name(quote["quotation_number"], p["letter"], p["category"]),
                 PDF + p["letter"].encode()) for p in quote.get("parts") or []]

    monkeypatch.setitem(sys.modules, "app.modules.quotations.pdf_service",
                        types.SimpleNamespace(generate_quotation_pdf=generate, generate_part_pdfs=generate_parts))
    monkeypatch.setattr(quotation_service, "sync_enquiry_status", lambda *a, **k: None)
    return calls


def _sent_updates(db):
    return [p for s, p in db.statements if "status='Sent'" in s]


def _draft_rows(db):
    rows = [p for s, p in db.statements if "INSERT INTO quotation_status_history" in s]
    return [r for r in rows if r["changes"] and json.loads(r["changes"]).get("kind") == "outlook_draft"]


def test_outlook_draft_returns_eml_and_does_not_record_sent(client_as, fake_db, monkeypatch, pdf_calls):
    """DD-017 (BUG-01): the .eml is a draft, not a send."""
    synced = []
    monkeypatch.setattr(quotation_service, "sync_enquiry_status", lambda *a, **k: synced.append(a))
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: _quote())
    response = client_as("Sales Manager").post(f"{API}/quotations/{QID}/outlook-draft", json=DRAFT_REQUEST)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("message/rfc822")
    assert 'filename="Quotation_QT-1.eml"' in response.headers["content-disposition"]
    msg = _parse(response.content)
    assert msg["To"] == "joshi@example.com" and msg["Cc"] == "boss@example.com" and msg["X-Unsent"] == "1"
    (attachment,) = list(msg.iter_attachments())
    assert attachment.get_filename() == "Quotation_QT-1.pdf"
    assert _sent_updates(fake_db) == [] and synced == []
    assert not [p for s, p in fake_db.statements if "INSERT INTO sales_activities" in s]
    (row,) = _draft_rows(fake_db)
    assert row["old"] == row["new"] == "Pending Approval"
    assert row["notes"] == "Outlook draft generated for joshi@example.com"
    assert json.loads(row["changes"]) == {
        "kind": "outlook_draft", "to": ["joshi@example.com"], "cc": ["boss@example.com"],
        "follow_up_at": "2026-12-10T05:30:00+00:00", "pdf_mode": "combined",
        "attachments": ["Quotation_QT-1.pdf"]}
    assert fake_db.commits == 1
    assert pdf_calls == [QID]


@pytest.mark.parametrize("status, approval", [("Draft", None), ("Pending Approval", "Pending"),
                                              ("Pending Approval", "Rejected"), ("Sent", "Approved")])
def test_outlook_draft_keeps_send_rules(client_as, fake_db, monkeypatch, pdf_calls, status, approval):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: _quote(status, approval))
    response = client_as("Admin").post(f"{API}/quotations/{QID}/outlook-draft", json=DRAFT_REQUEST)
    assert response.status_code == 409
    assert pdf_calls == [] and _sent_updates(fake_db) == [] and _draft_rows(fake_db) == [] and fake_db.commits == 0


def test_outlook_draft_from_negotiation_is_allowed(client_as, fake_db, monkeypatch, pdf_calls):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: _quote("Under Negotiation", "Approved"))
    assert client_as("Admin").post(f"{API}/quotations/{QID}/outlook-draft", json=DRAFT_REQUEST).status_code == 200


@pytest.mark.parametrize("change", [{"to": ["not-an-email"]}, {"to": []}, {"cc": ["x@"]}, {"subject": ""}])
def test_outlook_draft_validates_addresses(client_as, pdf_calls, change):
    response = client_as("Admin").post(f"{API}/quotations/{QID}/outlook-draft", json={**DRAFT_REQUEST, **change})
    assert response.status_code == 422


def test_outlook_draft_hidden_from_other_sales(client_as, fake_db, pdf_calls):
    response = client_as("Sales").post(f"{API}/quotations/{QID}/outlook-draft", json=DRAFT_REQUEST)
    assert response.status_code == 404 and pdf_calls == []


@pytest.mark.parametrize("role", ["Order / Store", "Store Team", "Accounts"])
def test_outlook_draft_forbidden_for_store_roles(client_as, role):
    assert client_as(role).post(f"{API}/quotations/{QID}/outlook-draft", json=DRAFT_REQUEST).status_code == 403


def test_mark_sent_still_accepts_other_channels(client_as, fake_db, monkeypatch):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: _quote())
    monkeypatch.setattr(quotation_service, "sync_enquiry_status", lambda *a, **k: None)
    response = client_as("Admin").post(f"{API}/quotations/{QID}/sent",
                                       json={"recipient": "+91 98200 00000", "channel": "WhatsApp"})
    assert response.status_code == 200
    assert _sent_updates(fake_db)[0]["channel"] == "WhatsApp"


# ---------------------------------------------------------------------------
# Form helpers: body preview, attendee options, email defaults
# ---------------------------------------------------------------------------

def _use(db):
    from app.db.session import get_db
    from app.main import app
    app.dependency_overrides[get_db] = lambda: db


def test_body_preview(client_as):
    client = client_as("Sales Manager")
    _use(UsersDB(enquiry=ENQUIRY))
    response = client.post(f"{API}/quotations/body-preview",
                           json={"enquiry_id": ENQ, "attendees": [U1], "requirement": "Radios"})
    assert response.status_code == 200
    assert "your discussion with Ravi Kumar, regarding your requirement of Radios." in response.json()["body_text"]


def test_body_preview_unknown_enquiry_is_404(client_as):
    response = client_as("Admin").post(f"{API}/quotations/body-preview", json={"enquiry_id": ENQ})
    assert response.status_code == 404


def test_attendee_options_lists_names_only(client_as):
    client = client_as("Sales")
    _use(UsersDB())
    response = client.get(f"{API}/quotations/attendee-options")
    assert response.status_code == 200
    assert response.json() == [{"user_id": U2, "name": "Anita Shah"}, {"user_id": U1, "name": "Ravi Kumar"}]


def test_email_draft_defaults(client_as, monkeypatch):
    client = client_as("Sales Manager")
    _use(UsersDB(enquiry=ENQUIRY))
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: {**_quote(), "attendees": [U1]})
    response = client.get(f"{API}/quotations/{QID}/email-draft")
    assert response.status_code == 200
    data = response.json()
    assert data["to"] == ["joshi@example.com"] and data["cc"] == []
    assert data["subject"] == "Quotation for radios"
    assert data["attachment_name"] == "Quotation_QT-1.pdf"
    assert data["body"].startswith("Dear Mr. Joshi,")
    assert "your discussion with Ravi Kumar" in data["body"]


def test_migration_018_only_adds_columns():
    sql = (Path(__file__).resolve().parents[1] / "migrations" / "018_quotation_body.sql").read_text(encoding="utf-8")
    assert "ADD COLUMN IF NOT EXISTS attendees" in sql and "ADD COLUMN IF NOT EXISTS body_text" in sql
    assert "DROP" not in sql.upper()


# ---------------------------------------------------------------------------
# Phase 4b: requirement full stop, CRLF .eml, rental PDF table
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("requirement", ["20 radios.", "20 radios..", "20 radios. ", " 20 radios .\n"])
def test_letter_body_strips_trailing_full_stop_from_requirement(requirement):
    body = letter.build_body_text("Mr. Joshi", [], requirement)
    assert "regarding your requirement of 20 radios.\n\nWe take this opportunity" in body
    assert ".." not in body


@pytest.mark.parametrize("requirement", ["20 radios.", "20 radios..", "20 radios. "])
def test_email_body_strips_trailing_full_stop_from_requirement(requirement):
    body = letter.default_email_body("Mr. Joshi", ["Ravi Kumar"], requirement, "Asha")
    assert "your discussion with Ravi Kumar, regarding your requirement of 20 radios.\n\n" in body
    assert ".." not in body


def test_requirement_inner_full_stops_are_kept():
    assert letter.clean_requirement("Motorola R7 v1.2 radios.") == "Motorola R7 v1.2 radios"
    assert letter.clean_requirement(None) == ""


# A body long enough that quoted-printable would have wrapped it with soft line breaks.
LONG_BODY = ("Dear Vikram,\n\nGreetings from Airtech Solutions.\n\n"
             + "This is with reference to your discussion with Ravi Kumar, regarding your requirement of "
             + "Motorola R7 FKP IS 350MHz radios for the StarLine Events annual show. " * 3
             + "\n\nWith Regards,\nAirtech Solutions India Private Limited.")


def _long_eml():
    html = letter.text_to_html(LONG_BODY)
    return html, letter.build_eml(["vikram@example.com"], [], "Quotation for radios", html, PDF,
                                  "QT-202612-82E976", text_body=LONG_BODY)


def test_eml_uses_crlf_line_endings_only():
    _, eml = _long_eml()
    assert b"\r\n" in eml
    assert b"\n" not in eml.replace(b"\r\n", b"")
    assert b"\r" not in eml.replace(b"\r\n", b"")


def test_eml_html_part_is_base64_and_decodes_to_exact_body():
    html, eml = _long_eml()
    part = _parse(eml).get_body(preferencelist=("html",))
    assert part["Content-Transfer-Encoding"] == "base64"
    assert part.get_payload(decode=True).decode("utf-8") == html
    assert "quoted-printable" not in eml.decode("ascii").lower()


def test_eml_plain_part_is_the_body_text():
    _, eml = _long_eml()
    part = _parse(eml).get_body(preferencelist=("plain",))
    plain = part.get_payload(decode=True).decode("utf-8")
    assert plain.replace("\r\n", "\n") == LONG_BODY
    assert "HTML-capable" not in plain


def test_eml_pdf_attachment_bytes_are_unchanged():
    pdf = bytes(range(256)) * 50 + b"\r\n\n\r%%EOF"
    msg = _parse(letter.build_eml(["a@b.test"], [], "S", "<p>x</p>", pdf, "QT-1", text_body="x"))
    (attachment,) = list(msg.iter_attachments())
    assert attachment.get_payload(decode=True) == pdf


def test_outlook_draft_plain_part_is_request_body(client_as, fake_db, monkeypatch, pdf_calls):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: _quote())
    response = client_as("Sales Manager").post(f"{API}/quotations/{QID}/outlook-draft", json=DRAFT_REQUEST)
    assert response.status_code == 200, response.text
    assert b"\n" not in response.content.replace(b"\r\n", b"")
    plain = _parse(response.content).get_body(preferencelist=("plain",)).get_payload(decode=True).decode()
    assert plain.replace("\r\n", "\n") == DRAFT_REQUEST["body"]


def _render_items_table(category, items):
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    folder = Path(quotation_service.__file__).with_name("templates")
    env = Environment(loader=FileSystemLoader(str(folder)), autoescape=select_autoescape(["html"]))
    part = {"title": "Offer", "category": category, "groups": [{"items": items}], "subtotal": "1,000.00",
            "total_basic_amount": "1,000.00", "taxable_amount": "1,000.00", "tax_amount": "180.00",
            "total": "1,180.00", "tax_type": "CGST/SGST", "tax_percent": "18", "freight": 0,
            "security_deposit": 0, "terms_html": ""}
    return env.get_template("quotation.html").render(
        parts=[part], body_paragraphs=[], master_terms_snapshot=[], customer_company="StarLine Events",
        customer_name="", category=category)


def test_rental_pdf_table_labels_and_months_cell():
    html = _render_items_table("Rental", [{
        "description": "Motorola R7", "quantity": 2, "unit": "Nos", "rate": "500.00",
        "rate_unit": "per month", "duration": 1, "duration_display": "1", "line_total": "1,000.00"}])
    table = html[html.index('class="items-table'):]
    head = table[table.index("<thead>"):table.index("</thead>")]
    assert "Amount</th>" in head and "Per Year" not in head
    assert "No. of<br>Months" in head
    body = html[html.index('<tbody class="items">'):]
    months_cell = body.split('<td class="center">')[3].split("</td>")[0]
    assert months_cell.split() == ["1", "Month"]  # DD-014: "12 Months" as in the formats
    assert "per month" not in body.split("</tbody>")[0]
