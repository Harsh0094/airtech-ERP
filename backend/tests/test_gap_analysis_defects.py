"""Regression tests for the defects listed in docs/GAP_ANALYSIS.md
("Defects found during review") and the quotation send-details schema risk."""
import re
from pathlib import Path

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.v1.endpoints import auth as auth_endpoints
from app.api.v1.endpoints import dashboard as dashboard_endpoints
from app.api.v1.endpoints import enquiries as enquiry_endpoints
from app.api.v1.endpoints import notifications as notification_endpoints
from app.modules.attachments import service as attachment_service
from app.modules.enquiries.service import ALLOWED_STATUS_TRANSITIONS, AUTO_STATUS_RULES
from app.modules.quotations import service as quotation_service
from app.modules.quotations.schemas import SentConfirmation
from app.modules.sales_orders.schemas import SorReview

API = "/api/v1"
ENQ = "11111111-1111-1111-1111-111111111111"
MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


# ---------------------------------------------------------------------------
# Defect 1: Sales Managers are locked out of enquiries (PRD §4)
# ---------------------------------------------------------------------------

ENQUIRY_CALLS = [
    ("get", "/enquiries/"),
    ("get", f"/enquiries/{ENQ}"),
    ("post", "/enquiries/"),
    ("put", f"/enquiries/{ENQ}"),
    ("patch", f"/enquiries/{ENQ}/status"),
    ("patch", f"/enquiries/{ENQ}/lost"),
    ("patch", f"/enquiries/{ENQ}/follow-up"),
]


@pytest.mark.parametrize("method,path", ENQUIRY_CALLS)
def test_defect1_sales_manager_can_reach_enquiry_endpoints(client_as, monkeypatch, method, path):
    monkeypatch.setattr(enquiry_endpoints, "get_enquiries", lambda db, current_user: [])
    monkeypatch.setattr(enquiry_endpoints, "get_enquiry_by_id", lambda *a, **k: None)

    # Control: a role outside the guard is rejected before body validation,
    # so a non-403 for the Sales Manager means the guard let them through.
    body = None if method == "get" else {}
    if method != "get":
        denied = client_as("Store Team").request(method.upper(), API + path, json=body)
        assert denied.status_code == 403

    response = client_as("Sales Manager").request(method.upper(), API + path, json=body)
    assert response.status_code != 403, response.text
    if path == "/enquiries/" and method == "get":
        assert response.status_code == 200
        assert response.json() == []


# ---------------------------------------------------------------------------
# Defect 2: quotation approval can be bypassed through /sent (PRD §10.3)
# ---------------------------------------------------------------------------

def _quote(status, approval_status):
    return {
        "quotation_id": "q1",
        "quotation_number": "QT-1",
        "enquiry_id": ENQ,
        "status": status,
        "approval_status": approval_status,
    }


@pytest.mark.parametrize("status,approval_status", [
    ("Pending Approval", "Pending"),
    ("Pending Approval", "Rejected"),
    ("Pending Approval", "Not Submitted"),
    ("Draft", "Not Submitted"),
    ("Draft", "Approved"),
])
def test_defect2_confirm_sent_rejects_unapproved_quotation(fake_db, monkeypatch, status, approval_status):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: _quote(status, approval_status))

    with pytest.raises(HTTPException) as exc:
        quotation_service.confirm_sent(fake_db, "q1", SentConfirmation(recipient="a@b.test"), {"user_id": "u1"})

    assert exc.value.status_code == 409
    assert fake_db.statements == []
    assert fake_db.commits == 0


# ---------------------------------------------------------------------------
# Defect 3: Store Team can't use notifications, dashboard or attachments
# ---------------------------------------------------------------------------

def test_defect3_store_team_can_use_notifications_dashboard_and_attachments(client_as, monkeypatch):
    monkeypatch.setattr(notification_endpoints.service, "unread_count", lambda db, user_id: 0)
    monkeypatch.setattr(dashboard_endpoints, "summary", lambda db, user: {"ok": True})
    monkeypatch.setattr(attachment_service, "list_attachments", lambda db, et, eid, user: [])
    client = client_as("Store Team")

    assert client.get(f"{API}/notifications/unread-count").status_code == 200
    assert client.get(f"{API}/dashboard/summary").status_code == 200
    assert client.get(f"{API}/attachments/sor/{ENQ}").status_code == 200


# ---------------------------------------------------------------------------
# Defect 4: enquiry status sync never fires after a quotation is sent
# ---------------------------------------------------------------------------

def test_defect4_confirm_sent_syncs_from_real_enquiry_statuses(fake_db, monkeypatch):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: _quote("Pending Approval", "Approved"))
    monkeypatch.setattr(quotation_service, "_history", lambda *a, **k: None)
    fired = []
    monkeypatch.setattr(quotation_service, "sync_enquiry_status",
                        lambda db, enquiry_id, event, actor, reason=None: fired.append((str(enquiry_id), event)))

    quotation_service.confirm_sent(fake_db, "q1", SentConfirmation(recipient="a@b.test"), {"user_id": "u1"})

    assert fired == [(ENQ, "quotation_sent")]
    source_statuses, target = AUTO_STATUS_RULES["quotation_sent"]
    assert target == "Quotation Sent"
    assert "Quotation in Progress" in source_statuses
    for status in source_statuses:
        assert status in ALLOWED_STATUS_TRANSITIONS, f"{status!r} is not an enquiry status"
        assert "Quotation Sent" in ALLOWED_STATUS_TRANSITIONS[status]
    assert fake_db.commits == 1


# ---------------------------------------------------------------------------
# Defect 5: unauthenticated self-registration
# ---------------------------------------------------------------------------

def test_defect5_register_requires_admin(client_as, monkeypatch):
    created = []
    monkeypatch.setattr(auth_endpoints, "register_user", lambda **kw: created.append(kw) or {
        "user_id": "u2", "name": kw["name"], "email": kw["email"], "role": "Sales"})
    body = {"name": "New User", "email": "new.user@example.com", "password": "Str0ng-Passw0rd!"}

    assert client_as(None).post(f"{API}/auth/register", json=body).status_code in (401, 403)
    assert client_as("Sales").post(f"{API}/auth/register", json=body).status_code == 403
    assert created == []

    response = client_as("Admin").post(f"{API}/auth/register", json=body)
    assert response.status_code == 201, response.text
    assert len(created) == 1


# ---------------------------------------------------------------------------
# Defect 6: SOR rejection doesn't require affected items (PRD §13)
# ---------------------------------------------------------------------------

def test_defect6_sor_rejection_requires_affected_items():
    base = {"decision": "Rejected", "rejection_category": "Pricing", "remarks": "Rate mismatch"}

    with pytest.raises(ValidationError, match="affected item"):
        SorReview(**base)
    with pytest.raises(ValidationError, match="affected item"):
        SorReview(**base, affected_items=["  "])

    assert SorReview(**base, affected_items=["Item 1"]).affected_items == ["Item 1"]
    assert SorReview(decision="Approved").affected_items == []


# ---------------------------------------------------------------------------
# Schema risk: quotations.channel / send_notes had no migration
# ---------------------------------------------------------------------------

def test_migrations_create_quotation_channel_and_send_notes():
    statements = []
    for path in sorted(MIGRATIONS.glob("*.sql")):
        # Same naive split as scripts/migrate.py
        statements += [s for s in path.read_text(encoding="utf-8").split(";") if s.strip()]

    def added(column):
        pattern = rf"ALTER\s+TABLE\s+quotations\s+ADD\s+COLUMN\s+(IF\s+NOT\s+EXISTS\s+)?{column}\b"
        return any(re.search(pattern, s, re.I) for s in statements)

    assert added("channel")
    assert added("send_notes")
