"""End-to-end: enquiry -> assignment -> follow-up -> quotation -> approval -> sent
-> customer Won -> PO/WO -> SOR -> Store rejects -> new SOR -> Store approval (full only)
-> partial and final delivery.

Runs every step through the HTTP API against a real, migrated PostgreSQL database
(see tests/pg_server.py) with real JWT logins for four users. Only the first Admin
is created out of band, by scripts/create_admin.py, because /auth/register is
Admin-only (PRD §4).

The Postman folder "Demo: Enquiry to Delivery" runs the same steps in the same order,
except the SOR rejection and re-submission.

No step sets the enquiry status by hand. It moves automatically
(docs/DESIGN_DECISIONS.md DD-001, DD-002): quotation created -> "Quotation in Progress",
sent -> "Quotation Sent", Won -> "Customer Confirmed", PO/WO registered -> "PO Sent",
SOR created -> "Order Requested", SOR rejected -> "Order Rejected – Sales Follow-up",
new SOR -> "Order Requested", SOR approved -> "Won". Every change, including
creation, lands in the status history with its actor and reason (DD-003), and Won
stamps won_at.

Batch 1 checks (docs/OLD_VS_NEW.md): the SOR must use the PO/WO's quotation, and the
Store user sees the enquiry and quotation only once an SOR links them (DD-005).
A second test logs in a user whose password hash was written by the old backend.
"""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text

from scripts.create_admin import create_admin

pytestmark = pytest.mark.e2e

API = "/api/v1"
PASSWORD = "Demo-Pass-123"


def _ok(response, expected=200):
    assert response.status_code == expected, f"{response.request.method} {response.request.url}: {response.status_code} {response.text}"
    return response.json()


def _audit_rows(database_url, record_id):
    engine = create_engine(database_url.replace("postgresql://", "postgresql+psycopg://", 1))
    try:
        with engine.connect() as connection:
            return [dict(row) for row in connection.execute(text(
                "SELECT action,before_data,after_data FROM sales_order_audit WHERE record_id=:id ORDER BY occurred_at,event_id"
            ), {"id": record_id}).mappings()]
    finally:
        engine.dispose()


def test_enquiry_to_final_delivery(e2e_client, e2e_database_url):
    client = e2e_client
    run = uuid4().hex[:8]

    # -- Users ---------------------------------------------------------------
    admin_email = f"admin-{run}@example.com"
    assert create_admin(e2e_database_url, "Demo Admin", admin_email, PASSWORD)

    def login(email):
        token = _ok(client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD}))["access_token"]
        return {"Authorization": f"Bearer {token}"}

    admin = login(admin_email)

    # Registration is Admin-only; anonymous callers are refused.
    assert client.post(f"{API}/auth/register", json={
        "name": "Anon", "email": f"anon-{run}@example.com", "password": PASSWORD}).status_code in (401, 403)

    users = {}
    for key, role in (("manager", "Sales Manager"), ("sales", "Sales"), ("store", "Store Team")):
        email = f"{key}-{run}@example.com"
        created = _ok(client.post(f"{API}/auth/register", headers=admin, json={
            "name": f"Demo {role}", "email": email, "password": PASSWORD, "role": role}), 201)
        assert created["role"] == role
        users[key] = {"id": created["user_id"], "headers": login(email)}
    manager, sales, store = (users[k]["headers"] for k in ("manager", "sales", "store"))
    sales_id = users["sales"]["id"]

    # -- 1. Create enquiry (lands in the unassigned queue) ---------------------
    enquiry = _ok(client.post(f"{API}/enquiries/", headers=manager, json={
        "customer_name": "Acme Hospital", "company_name": "Acme Healthcare Pvt Ltd",
        "contact_person": "R. Mehta", "email": "purchase@acme.example.com", "phone": "+91 98200 00000",
        "site_name": "Acme Andheri", "site_address": "Andheri East, Mumbai",
        "enquiry_type": "New Client", "enquiry_category": "Outright Sale",
        "requirement": "10 x walkie-talkie sets with chargers",
    }), 201)
    enquiry_id = enquiry["enquiry_id"]

    def enquiry_status():
        return _ok(client.get(f"{API}/enquiries/{enquiry_id}", headers=manager))["status"]
    assert enquiry["status"] == "New" and enquiry["assigned_to_user_id"] is None

    # Sales cannot see an enquiry they neither created nor own.
    assert client.get(f"{API}/enquiries/{enquiry_id}", headers=sales).status_code == 404

    # -- 2. Manager assigns it to the Sales employee ---------------------------
    assigned = _ok(client.patch(f"{API}/enquiries/{enquiry_id}/assign", headers=manager,
                                json={"assigned_to_user_id": sales_id}))
    assert assigned["assigned_to_user_id"] == sales_id
    history = _ok(client.get(f"{API}/enquiries/{enquiry_id}/assignment-history", headers=manager))
    assert [h["new_owner_id"] for h in history] == [sales_id]
    inbox = _ok(client.get(f"{API}/notifications/", headers=sales))
    assert any(n["category"] == "assignment" and n["entity_id"] == enquiry_id for n in inbox)
    assert _ok(client.get(f"{API}/enquiries/{enquiry_id}", headers=sales))["enquiry_id"] == enquiry_id

    # -- 3. Follow-up, completed with an outcome -------------------------------
    now = datetime.now(timezone.utc).replace(microsecond=0)
    follow_up = _ok(client.post(f"{API}/activities/", headers=sales, json={
        "enquiry_id": enquiry_id, "activity_type": "Follow-up", "title": "Call R. Mehta about requirement",
        "starts_at": (now + timedelta(hours=1)).isoformat(),
    }), 201)
    # Completing without an outcome is refused (PRD §7).
    assert client.post(f"{API}/activities/{follow_up['activity_id']}/complete", headers=sales,
                       json={"remarks": "no outcome"}).status_code == 422
    completed = _ok(client.post(f"{API}/activities/{follow_up['activity_id']}/complete", headers=sales, json={
        "outcome": "Quotation requested", "remarks": "Customer wants pricing for 10 sets",
        "next_follow_up_at": (now + timedelta(days=2)).isoformat(),
    }))
    assert completed["status"] == "Completed"
    assert completed["details"]["completion_history"][0]["outcome"] == "Quotation requested"
    activity_audit = _ok(client.get(f"{API}/activities/{follow_up['activity_id']}/history", headers=sales))
    assert [a["action"] for a in activity_audit] == ["created", "completed"]
    assert "completion_history" not in (activity_audit[1]["before_data"] or {})

    assert enquiry_status() == "New"

    # -- 4. Create quotation ---------------------------------------------------
    quote = _ok(client.post(f"{API}/quotations/", headers=sales, json={
        "enquiry_id": enquiry_id, "category": "Outright Sale", "subject": "Supply of 10 walkie-talkie sets",
        "validity_days": 30, "tax_percent": 18, "freight": 500,
        "terms": ["Payment 100% against delivery"], "scope_clauses": ["Installation included"],
        "items": [{"description": "Walkie-talkie set with charger", "quantity": 10, "rate": 2500}],
    }), 201)
    quotation_id = quote["quotation_id"]
    assert quote["status"] == "Draft" and quote["approval_status"] == "Not Submitted"
    assert enquiry_status() == "Quotation in Progress"
    # 10 x 2500 = 25000; + 500 freight = 25500 taxable; 18% = 4590; total 30090.
    assert float(quote["total_amount"]) == 30090.00

    # Approval cannot be skipped: a Draft can't be marked sent.
    assert client.post(f"{API}/quotations/{quotation_id}/sent", headers=sales,
                       json={"recipient": "purchase@acme.example.com"}).status_code == 409

    # -- 5. Submit for approval --------------------------------------------------
    submitted = _ok(client.post(f"{API}/quotations/{quotation_id}/status", headers=sales,
                                json={"status": "Pending Approval", "notes": "Please approve"}))
    assert submitted["status"] == "Pending Approval" and submitted["approval_status"] == "Pending"
    assert client.post(f"{API}/quotations/{quotation_id}/sent", headers=sales,
                       json={"recipient": "purchase@acme.example.com"}).status_code == 409
    assert client.post(f"{API}/quotations/{quotation_id}/approval", headers=sales,
                       json={"decision": "Approved"}).status_code == 403
    manager_inbox = _ok(client.get(f"{API}/notifications/", headers=manager))
    assert any(n["category"] == "quotation_approval" and n["entity_id"] == quotation_id for n in manager_inbox)

    # -- 6. Manager approves -----------------------------------------------------
    approved = _ok(client.post(f"{API}/quotations/{quotation_id}/approval", headers=manager,
                               json={"decision": "Approved", "comments": "Pricing OK"}))
    assert approved["approval_status"] == "Approved"

    # -- 7. Mark sent --------------------------------------------------------------
    sent = _ok(client.post(f"{API}/quotations/{quotation_id}/sent", headers=sales, json={
        "recipient": "purchase@acme.example.com", "channel": "Email", "notes": "Sent with datasheet"}))
    assert sent["status"] == "Sent" and sent["channel"] == "Email"
    assert _ok(client.get(f"{API}/enquiries/{enquiry_id}", headers=sales))["status"] == "Quotation Sent"

    # -- 8. Customer outcome: Won ------------------------------------------------
    won = _ok(client.post(f"{API}/quotations/{quotation_id}/status", headers=sales,
                          json={"status": "Won", "notes": "Customer accepted by phone"}))
    assert won["status"] == "Won"
    assert _ok(client.get(f"{API}/enquiries/{enquiry_id}", headers=sales))["status"] == "Customer Confirmed"
    quote_history = _ok(client.get(f"{API}/quotations/{quotation_id}/history", headers=sales))
    assert [h["new_status"] for h in quote_history] == ["Draft", "Pending Approval", "Sent", "Won"]

    # -- 9. Register PO/WO ---------------------------------------------------------
    po = _ok(client.post(f"{API}/orders/purchase-documents", headers=sales, json={
        "enquiry_id": enquiry_id, "quotation_id": quotation_id, "document_type": "PO",
        "document_number": f"PO-ACME-{run}", "document_date": now.date().isoformat(), "amount": "30090.00",
    }), 201)
    po_id = po["record_id"]
    assert po["status"] == "Registered"
    assert enquiry_status() == "PO Sent"

    # DD-005: before an SOR exists the Store user can't see the enquiry or quotation,
    # and customers and activities are closed to Store roles.
    assert client.get(f"{API}/enquiries/{enquiry_id}", headers=store).status_code == 404
    assert client.get(f"{API}/quotations/{quotation_id}", headers=store).status_code == 404
    assert enquiry_id not in [e["enquiry_id"] for e in _ok(client.get(f"{API}/enquiries/", headers=store))]
    assert quotation_id not in [q["quotation_id"] for q in _ok(client.get(f"{API}/quotations/", headers=store))]
    assert client.get(f"{API}/customers/", headers=store).status_code == 403
    assert client.get(f"{API}/activities/", headers=store, params={"enquiry_id": enquiry_id}).status_code == 403

    # The SOR must use the PO/WO's quotation: a PO/WO with no quotation can't start one.
    unlinked_po = _ok(client.post(f"{API}/orders/purchase-documents", headers=sales, json={
        "enquiry_id": enquiry_id, "document_type": "PO", "document_number": f"PO-NOQ-{run}"}), 201)
    assert client.post(f"{API}/orders/sor", headers=sales, json={
        "enquiry_id": enquiry_id, "purchase_document_id": unlinked_po["record_id"], "quotation_id": quotation_id,
        "items": [{"description": "Walkie-talkie set with charger", "quantity": 10, "rate": 2500}],
    }).status_code == 400
    assert enquiry_status() == "PO Sent"

    # -- 10. Create SOR ------------------------------------------------------------
    sor = _ok(client.post(f"{API}/orders/sor", headers=sales, json={
        "enquiry_id": enquiry_id, "purchase_document_id": po_id, "quotation_id": quotation_id,
        "items": [{"description": "Walkie-talkie set with charger", "quantity": 10, "rate": 2500}],
        "notes": "Deliver to Andheri site",
    }), 201)
    sor_id = sor["record_id"]
    item_id = sor["payload"]["items"][0]["item_id"]
    assert sor["status"] == "Pending Review"
    assert sor["payload"]["sor_number"].startswith(f"SOR-{datetime.now().year}-")
    assert enquiry_status() == "Order Requested"

    # DD-005: the SOR now links the enquiry and quotation, so the Store user can read them (read-only).
    assert _ok(client.get(f"{API}/enquiries/{enquiry_id}", headers=store))["enquiry_id"] == enquiry_id
    assert _ok(client.get(f"{API}/quotations/{quotation_id}", headers=store))["quotation_id"] == quotation_id
    assert quotation_id in [q["quotation_id"] for q in _ok(client.get(f"{API}/quotations/", headers=store))]
    assert client.post(f"{API}/quotations/{quotation_id}/status", headers=store,
                       json={"status": "Lost"}).status_code == 403

    # No delivery before Store approval.
    assert client.post(f"{API}/orders/sor/{sor_id}/deliveries", headers=store, json={
        "delivered_at": now.date().isoformat(), "quantities": {item_id: 1}}).status_code == 409

    # A second PO/WO doesn't move the enquiry back or forward (DD-001 fires only from its source status).
    _ok(client.post(f"{API}/orders/purchase-documents", headers=sales, json={
        "enquiry_id": enquiry_id, "quotation_id": quotation_id, "document_type": "WO",
        "document_number": f"WO-ACME-{run}"}), 201)
    assert enquiry_status() == "Order Requested"

    # -- 11. Store rejects the SOR, Sales re-submits (DD-002) --------------------
    queue = _ok(client.get(f"{API}/orders/sor", headers=store, params={"status": "Pending Review"}))
    assert sor_id in [row["record_id"] for row in queue]
    # A rejection needs category, remarks and at least one affected item.
    assert client.post(f"{API}/orders/sor/{sor_id}/review", headers=store, json={
        "decision": "Rejected", "rejection_category": "Pricing", "remarks": "Rate differs from PO"}).status_code == 422
    rejected = _ok(client.post(f"{API}/orders/sor/{sor_id}/review", headers=store, json={
        "decision": "Rejected", "rejection_category": "Pricing", "remarks": "Rate differs from PO",
        "affected_items": [item_id]}))
    assert rejected["status"] == "Rejected"
    assert enquiry_status() == "Order Rejected – Sales Follow-up"
    assert any(n["category"] == "sor_review" and n["entity_id"] == sor_id and n["message"] == "Rate differs from PO"
               for n in _ok(client.get(f"{API}/notifications/", headers=sales)))
    assert client.post(f"{API}/orders/sor/{sor_id}/deliveries", headers=store, json={
        "delivered_at": now.date().isoformat(), "quantities": {item_id: 1}}).status_code == 409

    rejected_sor = sor
    sor = _ok(client.post(f"{API}/orders/sor", headers=sales, json={
        "enquiry_id": enquiry_id, "purchase_document_id": po_id, "quotation_id": quotation_id,
        "previous_sor_id": rejected_sor["record_id"],
        "items": [{"description": "Walkie-talkie set with charger", "quantity": 10, "rate": 2500}],
        "notes": "Rate confirmed against PO",
    }), 201)
    sor_id = sor["record_id"]
    item_id = sor["payload"]["items"][0]["item_id"]
    assert sor["parent_id"] == rejected_sor["record_id"]
    assert sor["payload"]["sor_number"] != rejected_sor["payload"]["sor_number"]
    assert enquiry_status() == "Order Requested"
    # The rejected SOR is preserved, not overwritten.
    assert rejected_sor["record_id"] in [row["record_id"] for row in _ok(
        client.get(f"{API}/orders/sor", headers=store, params={"status": "Rejected"}))]

    # -- 12. Store review of the new SOR: full approval only ---------------------
    for partial in ({"decision": "Partially Approved"},
                    {"decision": "Approved", "affected_items": [item_id]}):
        assert client.post(f"{API}/orders/sor/{sor_id}/review", headers=store, json=partial).status_code == 422
    assert enquiry_status() == "Order Requested"
    assert client.post(f"{API}/orders/sor/{sor_id}/review", headers=sales,
                       json={"decision": "Approved"}).status_code == 403
    reviewed = _ok(client.post(f"{API}/orders/sor/{sor_id}/review", headers=store,
                               json={"decision": "Approved", "remarks": "Stock available"}))
    assert reviewed["status"] == "Approved"
    assert client.post(f"{API}/orders/sor/{sor_id}/review", headers=store,
                       json={"decision": "Approved"}).status_code == 409
    sales_inbox = _ok(client.get(f"{API}/notifications/", headers=sales))
    assert any(n["category"] == "sor_review" and n["entity_id"] == sor_id for n in sales_inbox)
    assert enquiry_status() == "Won"

    # -- 13. Partial delivery, then final delivery -------------------------------
    partial = _ok(client.post(f"{API}/orders/sor/{sor_id}/deliveries", headers=store, json={
        "delivered_at": now.date().isoformat(), "quantities": {item_id: 4}, "remarks": "First lot"}), 201)
    assert partial["status"] == "Partially Delivered"
    # Over-delivery is blocked: 6 remain.
    assert client.post(f"{API}/orders/sor/{sor_id}/deliveries", headers=store, json={
        "delivered_at": now.date().isoformat(), "quantities": {item_id: 7}}).status_code == 400
    final = _ok(client.post(f"{API}/orders/sor/{sor_id}/deliveries", headers=store, json={
        "delivered_at": (now + timedelta(days=3)).date().isoformat(), "quantities": {item_id: 6},
        "remarks": "Final lot"}), 201)
    assert final["status"] == "Delivered"
    assert [d["quantities"][item_id] for d in final["payload"]["deliveries"]] == ["4", "6"]
    assert client.post(f"{API}/orders/sor/{sor_id}/deliveries", headers=store, json={
        "delivered_at": now.date().isoformat(), "quantities": {item_id: 1}}).status_code == 409

    # -- Audit trail: every step recorded, before/after snapshots are distinct --
    actions = [row["action"] for row in _ok(client.get(f"{API}/orders/{sor_id}/history", headers=sales))]
    assert actions == ["created", "sor_reviewed", "delivery_recorded", "delivery_recorded"]
    audit = _audit_rows(e2e_database_url, sor_id)
    assert len(audit[1]["before_data"]["review_history"]) == 0
    assert len(audit[1]["after_data"]["review_history"]) == 1
    assert [len(audit[i]["before_data"]["deliveries"]) for i in (2, 3)] == [0, 1]
    assert [len(audit[i]["after_data"]["deliveries"]) for i in (2, 3)] == [1, 2]

    final_enquiry = _ok(client.get(f"{API}/enquiries/{enquiry_id}", headers=manager))
    assert final_enquiry["status"] == "Won"
    assert final_enquiry["won_at"] is not None
    assert datetime.fromisoformat(final_enquiry["won_at"]) >= datetime.fromisoformat(enquiry["created_at"])

    # -- Status history: every change, oldest first, with actor and reason -------
    history = _ok(client.get(f"{API}/enquiries/{enquiry_id}/status-history", headers=sales))
    store_id = _ok(client.get(f"{API}/auth/me", headers=store))["user_id"]
    manager_id = users["manager"]["id"]
    assert [(h["previous_status"], h["new_status"], h["source"], h["changed_by_user_id"]) for h in history] == [
        (None, "New", "enquiry_created", manager_id),
        ("New", "Quotation in Progress", "quotation_created", sales_id),
        ("Quotation in Progress", "Quotation Sent", "quotation_sent", sales_id),
        ("Quotation Sent", "Customer Confirmed", "quotation_won", sales_id),
        ("Customer Confirmed", "PO Sent", "purchase_document_registered", sales_id),
        ("PO Sent", "Order Requested", "sor_created", sales_id),
        ("Order Requested", "Order Rejected – Sales Follow-up", "sor_rejected", store_id),
        ("Order Rejected – Sales Follow-up", "Order Requested", "sor_created", sales_id),
        ("Order Requested", "Won", "sor_approved", store_id),
    ]
    assert history[-3]["reason"] == (
        f"SOR {rejected_sor['payload']['sor_number']} rejected (Pricing): Rate differs from PO")
    assert history[-2]["reason"] == (
        f"SOR {sor['payload']['sor_number']} created, replacing rejected SOR {rejected_sor['payload']['sor_number']}")
    assert history[1]["reason"] == f"Quotation {quote['quotation_number']} created"
    assert history[-1]["reason"] == f"SOR {sor['payload']['sor_number']} approved"
    assert [h["changed_at"] for h in history] == sorted(h["changed_at"] for h in history)
    assert any(n["category"] == "delivery" and n["entity_id"] == sor_id
               for n in _ok(client.get(f"{API}/notifications/", headers=sales)))


def test_user_created_by_old_backend_can_log_in(e2e_client, e2e_database_url):
    """A users row whose password_hash came from the old backend's hash_password
    (pbkdf2_sha256, URL-safe base64, decoded salt) can log in through /auth/login."""
    from tests.test_password_compat import OLD_HASH, OLD_PASSWORD

    email = f"legacy-{uuid4().hex[:8]}@example.com"
    assert create_admin(e2e_database_url, "Legacy User", email, "unused-Pass-123")
    engine = create_engine(e2e_database_url.replace("postgresql://", "postgresql+psycopg://", 1))
    try:
        with engine.begin() as connection:
            connection.execute(text("UPDATE users SET password_hash=:h WHERE email=:e"), {"h": OLD_HASH, "e": email})
    finally:
        engine.dispose()

    token = _ok(e2e_client.post(f"{API}/auth/login", json={"email": email, "password": OLD_PASSWORD}))
    assert token["access_token"]
    assert e2e_client.post(f"{API}/auth/login", json={"email": email, "password": "wrong"}).status_code == 401
