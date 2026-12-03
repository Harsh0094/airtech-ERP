"""DD-016 rules 1-3: company / site / Kind Attn. block, phone and email rules, ENQ-MMYYYY-NN."""
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.modules.enquiries import contact, utils
from app.modules.enquiries.schemas import EnquiryCreate, EnquiryUpdate
from tests.conftest import FakeResult
from tests.test_quotation_scope import _pdf_quote, _rendered_html

API = "/api/v1"
BASE = {"customer_name": "Zen Atlantis Pvt Ltd", "email": "ravi@zen.example", "enquiry_type": "New Client",
        "enquiry_category": "Rental", "requirement": "20 radios"}


def _errors(**payload):
    with pytest.raises(ValidationError) as exc:
        EnquiryCreate(**payload)
    return str(exc.value)


# Rule 2: phones and email ---------------------------------------------------------

def test_indian_mobile_is_stored_as_ten_digits_with_default_code():
    enquiry = EnquiryCreate(**BASE, phone="98200 00000")
    assert enquiry.phone == "9820000000"
    assert enquiry.phone_country_code == "+91"


@pytest.mark.parametrize("phone", ["982000000", "98200000001", "98200-ABCDE"])
def test_indian_mobile_must_have_exactly_ten_digits(phone):
    assert "Mobile" in _errors(**BASE, phone=phone) or "mobile" in _errors(**BASE, phone=phone)


def test_other_country_codes_take_4_to_14_digits():
    assert EnquiryCreate(**BASE, phone_country_code="+971", phone="501234567").phone == "501234567"
    assert "4 to 14" in _errors(**BASE, phone_country_code="+971", phone="123")


def test_country_code_must_look_like_plus_digits():
    assert "+91" in _errors(**BASE, phone_country_code="91", phone="9820000000")


def test_landline_alone_is_enough():
    enquiry = EnquiryCreate(**BASE, landline_number="022-2345 6789")
    assert enquiry.phone is None and enquiry.landline_number == "022-2345 6789"


def test_landline_needs_6_to_15_digits():
    assert "Landline" in _errors(**BASE, landline_number="12-34")


def test_mobile_or_landline_is_required():
    assert contact.NEED_ONE_PHONE in _errors(**BASE)
    assert contact.NEED_ONE_PHONE in _errors(**BASE, phone="  ", landline_number="")


def test_email_is_required_and_validated():
    payload = {k: v for k, v in BASE.items() if k != "email"}
    assert "email" in _errors(**payload, phone="9820000000")
    assert "email" in _errors(**payload, email="not-an-email", phone="9820000000")


def test_company_name_is_required_and_designation_is_kept():
    assert "Company name is required" in _errors(**{**BASE, "customer_name": "  "}, phone="9820000000")
    enquiry = EnquiryCreate(**BASE, phone="9820000000", contact_person="Mr. Joshi",
                            contact_designation=" Admin Manager ")
    assert enquiry.contact_designation == "Admin Manager"


def test_update_cannot_clear_email():
    with pytest.raises(ValidationError):
        EnquiryUpdate(email=None)


def test_update_checks_mobile_against_the_stored_code():
    stored = {"phone": "501234567", "phone_country_code": "+971", "landline_number": None}
    assert contact.check_contact_update(stored, {"phone": "50 999 8888"})["phone"] == "509998888"
    with pytest.raises(ValueError, match="10 digits"):
        contact.check_contact_update(stored, {"phone_country_code": "+91"})


def test_update_keeps_one_phone():
    stored = {"phone": "9820000000", "phone_country_code": "+91", "landline_number": None}
    with pytest.raises(ValueError, match="mobile or landline"):
        contact.check_contact_update(stored, {"phone": None})
    assert contact.check_contact_update(stored, {"phone": None, "landline_number": "022 2345 6789"})["phone"] is None


def test_update_leaves_older_free_text_mobiles_alone():
    legacy = {"phone": "+91 98200 00000 / 022-555", "phone_country_code": None, "landline_number": None}
    assert contact.check_contact_update(legacy, {"contact_person": "Ravi"}) == {"contact_person": "Ravi"}
    with pytest.raises(ValueError, match="Re-enter"):
        contact.check_contact_update(legacy, {"phone_country_code": "+91"})


def test_put_returns_422_for_a_bad_mobile(client_as, fake_db, monkeypatch):
    from app.api.v1.endpoints import enquiries as endpoint

    stored = {"enquiry_id": "e1", "phone": "9820000000", "phone_country_code": "+91", "landline_number": None}
    monkeypatch.setattr(endpoint, "get_enquiry_by_id", lambda **kw: stored)
    response = client_as("Sales").put(f"{API}/enquiries/e1", json={"phone": "12345"})
    assert response.status_code == 422
    assert "10 digits" in response.text


def test_display_mobile():
    assert contact.display_mobile("9820000000", "+91") == "+91 9820000000"
    assert contact.display_mobile("+91 98200 00000", None) == "+91 98200 00000"


# Rule 3: ENQ-MMYYYY-NN ------------------------------------------------------------

def test_period_is_the_business_month_in_india():
    # 30 Nov 2026 19:00 UTC is already 1 Dec 2026 in Asia/Kolkata.
    assert utils.enquiry_period(datetime(2026, 11, 30, 19, 0, tzinfo=timezone.utc)) == "122026"
    assert utils.enquiry_period(datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)) == "112026"


@pytest.mark.parametrize("value, number", [(1, "ENQ-122026-01"), (7, "ENQ-122026-07"),
                                           (99, "ENQ-122026-99"), (123, "ENQ-122026-123")])
def test_number_has_at_least_two_digits(value, number):
    assert utils.format_enquiry_number("122026", value) == number


class CounterDB:
    def __init__(self, value):
        self.value, self.statements = value, []

    def execute(self, statement, params=None):
        self.statements.append((str(statement), params or {}))
        result = FakeResult([{"enquiry_number": "x"}])
        result.scalar_one = lambda: self.value
        return result


def test_number_comes_from_the_monthly_counter_upsert():
    db = CounterDB(5)
    number = utils.generate_enquiry_number(db, datetime(2026, 12, 3, 6, 0, tzinfo=timezone.utc))
    assert number == "ENQ-122026-05"
    sql, params = db.statements[0]
    assert "INSERT INTO enquiry_number_counters" in sql and "ON CONFLICT (period) DO UPDATE" in sql
    assert "RETURNING last_value" in sql and params == {"period": "122026"}


def test_create_enquiry_takes_the_number_in_its_own_transaction(monkeypatch):
    from app.modules.enquiries import service

    monkeypatch.setattr(service, "_record_status_change", lambda *a, **k: None)
    db = CounterDB(3)
    db.commit = lambda: None
    data = EnquiryCreate(**BASE, phone="9820000000", contact_designation="Purchase Head").model_dump()
    service.create_enquiry(db, data, {"user_id": "u1", "full_name": "Asha"})
    counter_sql, insert = db.statements[0], db.statements[1]
    assert "enquiry_number_counters" in counter_sql[0]
    assert insert[1]["enquiry_number"].endswith("-03")
    assert insert[1]["contact_designation"] == "Purchase Head"
    assert insert[1]["phone_country_code"] == "+91"
    assert ":contact_designation" in insert[0] and ":phone_country_code" in insert[0]


# Rule 1: printed customer block ---------------------------------------------------

def test_pdf_prints_company_after_ms_site_and_kind_attn(monkeypatch):
    quote = {**_pdf_quote([]), "company_name": "", "customer_company": "", "customer_name": "Zen Atlantis Pvt Ltd",
             "site_name": "Powai", "contact_person": "Mr. Joshi", "contact_designation": "Admin Manager"}
    html = _rendered_html(monkeypatch, quote)
    assert "M/s. Zen Atlantis Pvt Ltd" in html
    assert "Powai" in html
    assert "Kind Attn. / Ref.:</strong>\n                Mr. Joshi, Admin Manager" in html


def test_pdf_keeps_the_legacy_company_name_first(monkeypatch):
    # Enquiries saved before DD-016: company_name still prints after M/s., as before.
    html = _rendered_html(monkeypatch, {**_pdf_quote([]), "contact_person": "Ravi"})
    assert "M/s. Acme &lt;Builders&gt;" in html
    assert "Kind Attn. / Ref.:</strong>\n                Ravi\n" in html


def test_pdf_has_no_kind_attn_line_without_a_contact(monkeypatch):
    assert "Kind Attn." not in _rendered_html(monkeypatch, _pdf_quote([]))
