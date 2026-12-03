"""DD-016 rule 4 (subject templates) and rule 5 (validity 1-120 days)."""
import json
import re

import pytest
from pydantic import ValidationError

from app.modules.quotation_terms import service as terms_service
from app.modules.quotation_terms.schemas import SubjectTemplateIn, TermsPreviewIn
from app.modules.quotations.schemas import QuotationCreate, QuotationDraftUpdate
from tests.conftest import FakeResult

API = "/api/v1"
TID = "6f1d2a10-0b5e-4c11-9a01-0000000d0161"
BODY = {"subject_text": "Quotation for Rental of Walkie-talkies", "sale_type": "Rental", "display_order": 10}


# Rule 4: subject templates -------------------------------------------------------

ADMIN_ONLY = [
    ("post", "/quotation-terms/subject-templates", BODY),
    ("put", f"/quotation-terms/subject-templates/{TID}", BODY),
    ("post", f"/quotation-terms/subject-templates/{TID}/activate", None),
    ("post", f"/quotation-terms/subject-templates/{TID}/deactivate", None),
    ("get", f"/quotation-terms/subject-templates/{TID}/history", None),
]


@pytest.mark.parametrize("role", ["Sales", "Sales Manager", "SDE", "Store Manager"])
@pytest.mark.parametrize("method, path, body", ADMIN_ONLY)
def test_subject_template_management_is_admin_only(client_as, fake_db, role, method, path, body):
    response = client_as(role).request(method.upper(), API + path, json=body)
    assert response.status_code == 403
    assert fake_db.statements == [] and fake_db.commits == 0


@pytest.mark.parametrize("role", ["Sales", "Sales Manager", "SDE", "Admin"])
def test_quotation_roles_read_templates_and_only_admin_sees_inactive(client_as, fake_db, role):
    assert client_as(role).get(f"{API}/quotation-terms/subject-templates?active_only=false").status_code == 200
    sql = next(s for s, _ in fake_db.statements if "FROM quotation_subject_templates" in s)
    assert ("is_active IS TRUE" in sql) == (role != "Admin")
    assert "ORDER BY display_order, subject_text" in sql


@pytest.mark.parametrize("role", ["Store Team", "Store Manager", "Accounts"])
def test_store_and_accounts_cannot_read_templates(client_as, role):
    assert client_as(role).get(f"{API}/quotation-terms/subject-templates").status_code == 403


def test_admin_creates_template_with_audit(client_as, fake_db):
    response = client_as("Admin").post(f"{API}/quotation-terms/subject-templates",
                                       json={**BODY, "subject_text": "  Quotation for   AMC of Walkie-talkies "})
    assert response.status_code == 201, response.text
    insert = next(p for s, p in fake_db.statements if "INSERT INTO quotation_subject_templates" in s)
    assert insert["subject_text"] == "Quotation for AMC of Walkie-talkies" and insert["is_active"] is True
    audit = next(p for s, p in fake_db.statements if "INSERT INTO quotation_terms_audit" in s)
    assert audit["entity"] == "subject_template" and audit["action"] == "created"
    assert fake_db.commits == 1


def test_duplicate_template_text_is_409(client_as, fake_db, monkeypatch):
    def execute(statement, params=None):
        fake_db.statements.append((str(statement), params or {}))
        return FakeResult([{"x": 1}]) if "SELECT 1 FROM quotation_subject_templates" in str(statement) else FakeResult()
    monkeypatch.setattr(fake_db, "execute", execute)
    response = client_as("Admin").post(f"{API}/quotation-terms/subject-templates", json=BODY)
    assert response.status_code == 409
    assert fake_db.commits == 0


def test_admin_deactivates_template_with_audit_never_deletes(client_as, fake_db, monkeypatch):
    row = {"template_id": TID, **BODY, "is_active": True}
    monkeypatch.setattr(terms_service, "_fetch", lambda db, entity, rid: dict(row))
    response = client_as("Admin").post(f"{API}/quotation-terms/subject-templates/{TID}/deactivate")
    assert response.status_code == 200, response.text
    update = next(p for s, p in fake_db.statements if "UPDATE quotation_subject_templates" in s)
    assert update["is_active"] is False
    audit = next(p for s, p in fake_db.statements if "INSERT INTO quotation_terms_audit" in s)
    assert audit["action"] == "deactivated" and json.loads(audit["before"]) == {"is_active": True}
    assert not any("DELETE" in s for s, _ in fake_db.statements)


def test_template_text_and_sale_type_are_checked():
    with pytest.raises(ValidationError):
        SubjectTemplateIn(subject_text="   ")
    with pytest.raises(ValidationError):
        SubjectTemplateIn(subject_text="x", sale_type="Lease")
    assert SubjectTemplateIn(subject_text="x").sale_type is None


def test_migration_024_seeds_four_complete_subjects():
    from pathlib import Path
    sql = (Path(__file__).resolve().parents[1] / "migrations" / "024_boss_feedback.sql").read_text(encoding="utf-8")
    for subject in ("Quotation for Rental of Walkie-talkies'",
                    "Quotation for Rental of Walkie-talkies, Base Station & Amplifiers'",
                    "Quotation for Outright Sale of Walkie-talkies'", "Quotation for AMC of Walkie-talkies'"):
        assert subject in sql
    assert "…" not in sql and not re.search(r"^s*(DROP|ALTER TABLE w+ DROP)", sql, re.M | re.I)


# Rule 5: validity 1-120 ----------------------------------------------------------

ITEMS = [{"description": "K90", "quantity": 1, "rate": 10}]


@pytest.mark.parametrize("days", [1, 120])
def test_validity_inside_the_range_is_accepted(days):
    QuotationCreate(enquiry_id=TID, category="Rental", subject="s", items=ITEMS, validity_days=days)
    QuotationDraftUpdate(validity_days=days)
    TermsPreviewIn(category="Rental", validity_days=days)


@pytest.mark.parametrize("days", [0, 121, 365])
def test_validity_outside_the_range_is_rejected(days):
    with pytest.raises(ValidationError):
        QuotationCreate(enquiry_id=TID, category="Rental", subject="s", items=ITEMS, validity_days=days)
    with pytest.raises(ValidationError):
        QuotationDraftUpdate(validity_days=days)
    with pytest.raises(ValidationError):
        TermsPreviewIn(category="Rental", validity_days=days)


def test_api_returns_422_for_validity_121(client_as):
    response = client_as("Sales").post(f"{API}/quotations/", json={
        "enquiry_id": TID, "category": "Rental", "subject": "s", "items": ITEMS, "validity_days": 121})
    assert response.status_code == 422
    assert "validity_days" in response.text
