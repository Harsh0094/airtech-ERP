"""End-to-end checks of DD-016 against real PostgreSQL (see tests/pg_server.py)."""
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.modules.enquiries.utils import enquiry_period, generate_enquiry_number
from tests.test_e2e_enquiry_to_delivery import API, _ok, _setup_users

pytestmark = pytest.mark.e2e


def test_enquiry_numbers_follow_the_monthly_sequence(e2e_client, e2e_database_url):
    client, run = e2e_client, uuid4().hex[:6].lower()
    manager = _setup_users(client, e2e_database_url, run)["manager"]["headers"]

    def create(**contact):
        return _ok(client.post(f"{API}/enquiries/", headers=manager, json={
            "customer_name": "Zen Atlantis Pvt Ltd", "site_name": "Powai", "email": "buyer@example.com",
            "contact_person": "Mr. Joshi", "contact_designation": "Admin Manager",
            "enquiry_type": "New Client", "enquiry_category": "Rental", "requirement": "radios", **contact}), 201)

    first = create(phone="98200 44444")
    second = create(landline_number="022 2345 6789")
    period = enquiry_period()
    match_first = re.fullmatch(rf"ENQ-{period}-(\d{{2,}})", first["enquiry_number"])
    match_second = re.fullmatch(rf"ENQ-{period}-(\d{{2,}})", second["enquiry_number"])
    assert match_first and match_second
    assert int(match_second.group(1)) == int(match_first.group(1)) + 1

    assert first["phone"] == "9820044444" and first["phone_country_code"] == "+91"
    assert first["contact_designation"] == "Admin Manager"
    assert second["phone"] is None and second["landline_number"] == "022 2345 6789"

    missing = client.post(f"{API}/enquiries/", headers=manager, json={
        "customer_name": "X", "email": "x@example.com", "enquiry_type": "New Client",
        "enquiry_category": "Rental", "requirement": "r"})
    assert missing.status_code == 422 and "mobile or landline" in missing.text

    edited = client.put(f"{API}/enquiries/{first['enquiry_id']}", headers=manager, json={"phone": "12345"})
    assert edited.status_code == 422
    edited = _ok(client.put(f"{API}/enquiries/{first['enquiry_id']}", headers=manager,
                            json={"phone_country_code": "+971", "phone": "50 123 4567"}))
    assert edited["phone"] == "501234567" and edited["phone_country_code"] == "+971"


def test_concurrent_creators_never_share_a_number(e2e_database_url):
    engine = create_engine(e2e_database_url.replace("postgresql://", "postgresql+psycopg://", 1), pool_size=10)
    Session = sessionmaker(bind=engine)
    # A month no other test uses, so the counter starts at 1.
    when = datetime(2031, 3, 15, 6, 0, tzinfo=timezone.utc)

    def take(_):
        with Session() as session:
            number = generate_enquiry_number(session, when)
            session.commit()
            return number

    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            numbers = list(pool.map(take, range(24)))
        with Session() as session:
            generate_enquiry_number(session, when)
            session.rollback()  # a rolled-back create leaves no gap
        assert take(None) == "ENQ-032031-25"
    finally:
        engine.dispose()
    assert sorted(numbers) == [f"ENQ-032031-{n:02d}" for n in range(1, 25)]


def test_accessories_part_terms_and_subject_templates(e2e_client, e2e_database_url):
    client, run = e2e_client, uuid4().hex[:6].lower()
    users = _setup_users(client, e2e_database_url, run)
    admin, sales = users["admin"]["headers"], users["sales"]["headers"]

    term = _ok(client.post(f"{API}/quotation-terms/master", headers=admin, json={
        "term_name": f"Accessory warranty {run}", "term_text": f"Accessories carry 6 months warranty ({run}).",
        "applicable_accessories": True, "display_order": 99999}), 201)
    assert term["applicable_accessories"] is True and term["applicable_outright_sale"] is False
    texts = [t["text"] for t in _ok(client.post(f"{API}/quotation-terms/preview", headers=sales, json={
        "category": "Accessories (Outright)", "validity_days": 120}))]
    assert f"Accessories carry 6 months warranty ({run})." in texts and texts[-1] == "Payment: Advance."
    outright = [t["text"] for t in _ok(client.post(f"{API}/quotation-terms/preview", headers=sales, json={
        "category": "Outright Sale"}))]
    assert f"Accessories carry 6 months warranty ({run})." not in outright
    assert client.post(f"{API}/quotation-terms/preview", headers=sales,
                       json={"category": "Rental", "validity_days": 121}).status_code == 422

    seeded = [t["subject_text"] for t in _ok(client.get(f"{API}/quotation-terms/subject-templates", headers=sales))]
    assert "Quotation for Rental of Walkie-talkies, Base Station & Amplifiers" in seeded
    created = _ok(client.post(f"{API}/quotation-terms/subject-templates", headers=admin, json={
        "subject_text": f"Quotation for Accessories {run}", "sale_type": "Accessories (Outright)"}), 201)
    assert client.post(f"{API}/quotation-terms/subject-templates", headers=admin,
                       json={"subject_text": f"quotation for accessories {run}"}).status_code == 409
    _ok(client.post(f"{API}/quotation-terms/subject-templates/{created['template_id']}/deactivate", headers=admin))
    active = [t["template_id"] for t in _ok(client.get(f"{API}/quotation-terms/subject-templates", headers=sales))]
    assert created["template_id"] not in active
    history = _ok(client.get(f"{API}/quotation-terms/subject-templates/{created['template_id']}/history", headers=admin))
    assert [h["action"] for h in history] == ["created", "deactivated"]
