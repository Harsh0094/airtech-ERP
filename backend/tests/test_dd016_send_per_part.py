"""DD-016 rule 8: send a multi-part quotation as one PDF or as one PDF per part in the same email."""
import json
from io import BytesIO

import pytest

from app.modules.quotations import letter, pdf_service
from app.modules.quotations import service as quotation_service
from app.modules.quotations.schemas import OutlookDraftIn
from tests.test_quotation_pdf_parts import NOTE, PART_A_ITEMS, PART_B_ITEMS, _part, _parts_html
from tests.test_quotation_scope import _pdf_quote, _rendered_html
from tests.test_quotation_send import API, DRAFT_REQUEST, PDF, QID, _parse, _quote, _sent_updates, pdf_calls  # noqa: F401
from app.modules.quotations import scope


def _two_parts(status="Pending Approval"):
    return {**_quote(status), "parts": [
        {"letter": "A", "category": "Accessories (Outright)", "title": "Accessories"},
        {"letter": "B", "category": "Rental", "title": "Rental of walkie-talkies"},
    ]}


# Names and the .eml ---------------------------------------------------------------

def test_part_attachment_names():
    assert letter.part_attachment_name("QT-202612-ABC123", "A", "Accessories (Outright)") == \
        "Quotation_QT-202612-ABC123_Part-A_Accessories-Outright.pdf"
    assert letter.part_attachment_name("QT-1-R2", "B", "Airtime/Frequency") == "Quotation_QT-1-R2_Part-B_Airtime-Frequency.pdf"
    assert letter.part_attachment_name("QT-1", "C", None) == "Quotation_QT-1_Part-C_Part.pdf"


def test_eml_carries_every_part_pdf_unchanged():
    eml = letter.build_eml(["a@example.com"], [], "Quotation", "<p>x</p>", None, "QT-1",
                           attachments=[("A.pdf", PDF + b"A"), ("B.pdf", PDF + b"B")])
    attachments = list(_parse(eml).iter_attachments())
    assert [a.get_filename() for a in attachments] == ["A.pdf", "B.pdf"]
    assert [a.get_content() for a in attachments] == [PDF + b"A", PDF + b"B"]
    assert all(a.get_content_type() == "application/pdf" for a in attachments)


def test_pdf_mode_defaults_to_combined_and_is_checked():
    assert OutlookDraftIn(**DRAFT_REQUEST).pdf_mode == "combined"
    with pytest.raises(ValueError):
        OutlookDraftIn(**DRAFT_REQUEST, pdf_mode="zip")


# The endpoint ---------------------------------------------------------------------

def _history_changes(db):
    rows = [p for s, p in db.statements if "INSERT INTO quotation_status_history" in s]
    return json.loads(rows[-1]["changes"]) if rows and rows[-1]["changes"] else None


def test_separate_pdfs_per_part_in_one_email(client_as, fake_db, monkeypatch, pdf_calls):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: _two_parts())
    response = client_as("Sales Manager").post(f"{API}/quotations/{QID}/outlook-draft",
                                               json={**DRAFT_REQUEST, "pdf_mode": "per_part"})
    assert response.status_code == 200, response.text
    assert 'filename="Quotation_QT-1.eml"' in response.headers["content-disposition"]
    names = ["Quotation_QT-1_Part-A_Accessories-Outright.pdf", "Quotation_QT-1_Part-B_Rental.pdf"]
    attachments = list(_parse(response.content).iter_attachments())
    assert [a.get_filename() for a in attachments] == names
    assert [a.get_content() for a in attachments] == [PDF + b"A", PDF + b"B"]
    assert pdf_calls == [("parts", QID)]
    # DD-017: the draft is recorded, not sent. "Mark as sent" carries the mode and names.
    assert _sent_updates(fake_db) == []
    changes = _history_changes(fake_db)
    assert changes["kind"] == "outlook_draft" and changes["pdf_mode"] == "per_part" and changes["attachments"] == names


def test_combined_send_records_its_mode(client_as, fake_db, monkeypatch, pdf_calls):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: _two_parts())
    response = client_as("Sales Manager").post(f"{API}/quotations/{QID}/outlook-draft", json=DRAFT_REQUEST)
    assert response.status_code == 200, response.text
    assert [a.get_filename() for a in _parse(response.content).iter_attachments()] == ["Quotation_QT-1.pdf"]
    assert pdf_calls == [QID]
    changes = _history_changes(fake_db)
    assert changes["pdf_mode"] == "combined" and changes["attachments"] == ["Quotation_QT-1.pdf"]


def test_single_part_quotation_always_gets_one_pdf(client_as, fake_db, monkeypatch, pdf_calls):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: _quote())
    response = client_as("Sales Manager").post(f"{API}/quotations/{QID}/outlook-draft",
                                       json={**DRAFT_REQUEST, "pdf_mode": "per_part"})
    assert [a.get_filename() for a in _parse(response.content).iter_attachments()] == ["Quotation_QT-1.pdf"]
    assert pdf_calls == [QID]
    assert _history_changes(fake_db)["pdf_mode"] == "per_part"


def test_per_part_send_keeps_the_send_rules(client_as, fake_db, monkeypatch, pdf_calls):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: _two_parts("Draft"))
    response = client_as("Sales Manager").post(f"{API}/quotations/{QID}/outlook-draft",
                                       json={**DRAFT_REQUEST, "pdf_mode": "per_part"})
    assert response.status_code == 409
    assert pdf_calls == [] and _sent_updates(fake_db) == []


def test_mark_sent_on_another_channel_stores_no_pdf_mode(client_as, fake_db, monkeypatch, pdf_calls):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: _two_parts())
    response = client_as("Sales Manager").post(f"{API}/quotations/{QID}/sent",
                                       json={"recipient": "Ravi", "channel": "WhatsApp"})
    assert response.status_code == 200, response.text
    assert _sent_updates(fake_db)[0]["pdf_mode"] is None
    assert _history_changes(fake_db) is None


def test_email_draft_defaults_list_the_attachments_of_each_option(monkeypatch):
    monkeypatch.setattr(quotation_service, "_enquiry_row", lambda db, eid: {"email": "a@example.com"})
    monkeypatch.setattr(quotation_service, "resolved_sender",
                        lambda db, q, e: {"sender_name": "Asha", "sender_mobile": "", "sender_tel": ""})
    monkeypatch.setattr(letter, "attendee_names", lambda db, ids: [])
    defaults = quotation_service.email_draft_defaults(None, _two_parts(), {"user_id": "u"})
    assert defaults["part_count"] == 2
    assert defaults["attachment_names"] == {
        "combined": ["Quotation_QT-1.pdf"],
        "per_part": ["Quotation_QT-1_Part-A_Accessories-Outright.pdf", "Quotation_QT-1_Part-B_Rental.pdf"]}
    single = quotation_service.email_draft_defaults(None, _quote(), {"user_id": "u"})
    assert single["attachment_names"]["per_part"] == ["Quotation_QT-1.pdf"]


# The adapter: each part printed as its own quotation -------------------------------

def _raw_two_part_quote():
    rental_scope = scope.default_rental_clauses("Zen Atlantis")
    return {
        **_pdf_quote(scope.default_rental_clauses("Zen Atlantis")), "customer_company": "Zen Atlantis",
        "company_name": "Zen Atlantis", "category": "Accessories (Outright)", "tax_type": "CGST/SGST",
        "body_paragraphs": ["Dear Sir,", "Greetings from Airtech Solutions."],
        "terms": [], "subtotal": 999999, "total_amount": 999999, "sender_name": "Prince Bajwa",
        "parts": [
            _part(1, "Accessories (Outright)", "Accessories for the radios", PART_A_ITEMS, show_tax=False,
                  terms=["Accessory warranty 6 months.", "Payment: 100% Advance."]),
            _part(2, "Rental", "Rental offer for Walkie-talkie & Amplifier", PART_B_ITEMS, note=NOTE,
                  terms=["Billing: Beginning of Half yearly.", "Jurisdiction clause."],
                  scope_clauses=rental_scope, scope_subtitle="RENTAL EQUIPMENT"),
        ],
    }


def _render_only(monkeypatch, index):
    narrowed = pdf_service.only_part(_raw_two_part_quote(), index)
    # The adapter's get_quotation joins the saved terms into the renderer's text field.
    return narrowed, _rendered_html(monkeypatch, {**narrowed, "terms": "\n".join(narrowed["terms"]),
                                                  "parts": pdf_service.prepare_parts(narrowed)})


def test_only_part_narrows_items_money_terms_and_scope():
    raw = _raw_two_part_quote()
    narrowed = pdf_service.only_part(raw, 1)
    assert [p["title"] for p in narrowed["parts"]] == ["Rental offer for Walkie-talkie & Amplifier"]
    assert narrowed["category"] == "Rental" and narrowed["items"] == raw["parts"][1]["items"]
    assert narrowed["terms"] == ["Billing: Beginning of Half yearly.", "Jurisdiction clause."]
    assert narrowed["subtotal"] == raw["parts"][1]["subtotal"] and narrowed["scope_clauses"] == []
    assert raw["parts"][0]["title"] == "Accessories for the radios" and len(raw["parts"]) == 2  # not mutated


def test_each_part_pdf_prints_only_its_own_items_terms_and_scope(monkeypatch):
    _, part_a = _render_only(monkeypatch, 0)
    assert '<ul class="part-index">' not in part_a and "Part A:" not in part_a
    assert "Accessory warranty 6 months." in part_a and "Jurisdiction clause." not in part_a
    assert "RF Cable for Base Station" in part_a and '<section class="scope-section">' not in part_a
    _, part_b = _render_only(monkeypatch, 1)
    assert '<ul class="part-index">' not in part_b and "Part B:" not in part_b
    assert "Jurisdiction clause." in part_b and "Accessory warranty 6 months." not in part_b
    assert "RF Cable for Base Station" not in part_b and part_b.count('<section class="scope-section">') == 1
    assert NOTE in part_b
    assert part_a.count('<section class="signature-section">') == part_b.count('<section class="signature-section">') == 1


def test_the_two_part_combined_pdf_still_lists_both_parts(monkeypatch):
    raw = _raw_two_part_quote()
    html = _rendered_html(monkeypatch, {**raw, "parts": pdf_service.prepare_parts(raw)})
    part_a, part_b = _parts_html(html)
    assert "Accessory warranty 6 months." in part_a and "Jurisdiction clause." in part_b


def test_generate_part_pdfs_renders_each_part_with_its_own_name(monkeypatch):
    seen = []

    def render(quotation_id):
        seen.append((quotation_id, pdf_service._ONLY_PART.get()))
        return BytesIO(PDF + str(pdf_service._ONLY_PART.get()).encode())

    monkeypatch.setattr(pdf_service, "generate_quotation_pdf", render)
    out = pdf_service.generate_part_pdfs(QID, _two_parts())
    assert seen == [(QID, 0), (QID, 1)]
    assert out == [("Quotation_QT-1_Part-A_Accessories-Outright.pdf", PDF + b"0"),
                   ("Quotation_QT-1_Part-B_Rental.pdf", PDF + b"1")]
    assert pdf_service._ONLY_PART.get() is None


def test_adapter_reads_one_part_while_the_marker_is_set(monkeypatch):
    raw = _raw_two_part_quote()

    class DB:
        def execute(self, *a, **k):
            from tests.conftest import FakeResult
            return FakeResult([{"customer_name": "Zen Atlantis"}])

        def close(self):
            pass

    monkeypatch.setattr(pdf_service, "SessionLocal", DB)
    monkeypatch.setattr(pdf_service, "_get_quote", lambda db, qid: {**raw, "enquiry_id": "e", "body_text": "Dear Sir,"})
    monkeypatch.setattr(pdf_service, "resolved_sender", lambda db, q, e: {})
    assert len(pdf_service.get_quotation(QID)["parts"]) == 2
    token = pdf_service._ONLY_PART.set(1)
    try:
        q = pdf_service.get_quotation(QID)
    finally:
        pdf_service._ONLY_PART.reset(token)
    assert [p["letter"] for p in q["parts"]] == ["B"] and q["category"] == "Rental"
