"""End-to-end: enquiry -> assignment -> follow-up -> quotation -> approval -> sent
-> customer negotiates -> re-sent -> customer Won -> PO/WO -> SOR -> Store rejects -> new SOR
-> Store approval (full only) -> partial and final delivery.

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
Batch 2 checks (docs/ROADMAP.md §2): follow-up outcomes from the configured list (DD-006), the next
follow-up scheduled on completion and on sending (DD-007), the submitter cannot approve (DD-008),
customer responses (DD-009), send notes in history, SOR delivery fields and totals, the PO/WO amount
check and actor names in history. A second scenario covers Revision Requested and both Lost paths.

Another test logs in a user whose password hash was written by the old backend.
"""
from datetime import date, datetime, timedelta, timezone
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


def _setup_users(client, database_url, run):
    """Create the first Admin out of band, then a Sales Manager, a Sales, a Store Team and a
    Store Manager user."""
    admin_email = f"admin-{run}@example.com"
    assert create_admin(database_url, "Demo Admin", admin_email, PASSWORD)

    def login(email):
        token = _ok(client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD}))["access_token"]
        return {"Authorization": f"Bearer {token}"}

    admin = login(admin_email)
    users = {"admin": {"id": _ok(client.get(f"{API}/auth/me", headers=admin))["user_id"], "headers": admin}}
    for key, role in (("manager", "Sales Manager"), ("sales", "Sales"), ("store", "Store Team"),
                      ("store_manager", "Store Manager")):
        email = f"{key}-{run}@example.com"
        created = _ok(client.post(f"{API}/auth/register", headers=admin, json={
            "name": f"Demo {role}", "email": email, "password": PASSWORD, "role": role}), 201)
        assert created["role"] == role
        users[key] = {"id": created["user_id"], "headers": login(email)}
    return users


def _delivery(days=7):
    return {"delivery_date": (datetime.now(timezone.utc) + timedelta(days=days)).date().isoformat(),
            "delivery_address": "Acme Andheri, Andheri East, Mumbai", "payment_terms": "100% against delivery"}


def _activities(client, headers, enquiry_id):
    return _ok(client.get(f"{API}/activities/", headers=headers, params={"enquiry_id": enquiry_id}))


def test_enquiry_to_final_delivery(e2e_client, e2e_database_url):
    client = e2e_client
    run = uuid4().hex[:8]

    # -- Users ---------------------------------------------------------------
    users = _setup_users(client, e2e_database_url, run)
    admin = users["admin"]["headers"]

    # Registration is Admin-only; anonymous callers are refused.
    assert client.post(f"{API}/auth/register", json={
        "name": "Anon", "email": f"anon-{run}@example.com", "password": PASSWORD}).status_code in (401, 403)

    manager, sales, store = (users[k]["headers"] for k in ("manager", "sales", "store"))
    sales_id = users["sales"]["id"]

    # -- 1. Create enquiry (lands in the unassigned queue) ---------------------
    enquiry = _ok(client.post(f"{API}/enquiries/", headers=manager, json={
        "customer_name": "Acme Hospital", "company_name": "Acme Healthcare Pvt Ltd",
        "contact_person": "R. Mehta", "email": "purchase@acme.example.com", "phone_country_code": "+91", "phone": "98200 00000",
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
    assert (history[0]["new_owner_name"], history[0]["assigned_by_name"]) == ("Demo Sales", "Demo Sales Manager")
    inbox = _ok(client.get(f"{API}/notifications/", headers=sales))
    assert any(n["category"] == "assignment" and n["entity_id"] == enquiry_id for n in inbox)
    assert _ok(client.get(f"{API}/enquiries/{enquiry_id}", headers=sales))["enquiry_id"] == enquiry_id

    # -- 3. Follow-up, completed with an outcome -------------------------------
    now = datetime.now(timezone.utc).replace(microsecond=0)
    follow_up = _ok(client.post(f"{API}/activities/", headers=sales, json={
        "enquiry_id": enquiry_id, "activity_type": "Follow-up", "title": "Call R. Mehta about requirement",
        "starts_at": (now + timedelta(hours=1)).isoformat(),
    }), 201)
    assert _ok(client.get(f"{API}/enquiries/{enquiry_id}", headers=sales))["next_follow_up_at"] is not None
    # Completing without an outcome is refused (PRD §7), and so is an outcome not on the list (DD-006).
    assert client.post(f"{API}/activities/{follow_up['activity_id']}/complete", headers=sales,
                       json={"remarks": "no outcome"}).status_code == 422
    assert client.post(f"{API}/activities/{follow_up['activity_id']}/complete", headers=sales,
                       json={"outcome": "Quotation requested"}).status_code == 422
    options = _ok(client.get(f"{API}/activities/follow-up-outcomes", headers=sales))["outcomes"]
    interested = next(o for o in options if o["label"] == "Interested – quotation requested")
    assert interested["requires_next_follow_up"] and interested["suggested_next_at"]
    # The outcome has a next-date rule, so a next date is required.
    assert client.post(f"{API}/activities/{follow_up['activity_id']}/complete", headers=sales,
                       json={"outcome": interested["label"]}).status_code == 422
    next_at = now + timedelta(days=2)
    completed = _ok(client.post(f"{API}/activities/{follow_up['activity_id']}/complete", headers=sales, json={
        "outcome": interested["label"], "remarks": "Customer wants pricing for 10 sets",
        "next_follow_up_at": next_at.isoformat(),
    }))
    assert completed["status"] == "Completed"
    entry = completed["details"]["completion_history"][0]
    assert entry["outcome"] == "Interested – quotation requested"
    activity_audit = _ok(client.get(f"{API}/activities/{follow_up['activity_id']}/history", headers=sales))
    assert [a["action"] for a in activity_audit] == ["created", "completed"]
    assert "completion_history" not in (activity_audit[1]["before_data"] or {})
    assert activity_audit[0]["actor_name"] == "Demo Sales"

    # DD-007: completing with a next date scheduled the next Follow-up and set the enquiry's next follow-up.
    scheduled = [a for a in _activities(client, sales, enquiry_id) if a["status"] == "Scheduled"]
    assert [a["activity_id"] for a in scheduled] == [entry["next_activity_id"]]
    assert scheduled[0]["title"] == "Follow-up: Interested – quotation requested"
    assert scheduled[0]["owner_name"] == "Demo Sales"
    assert datetime.fromisoformat(scheduled[0]["starts_at"]) == next_at
    assert datetime.fromisoformat(
        _ok(client.get(f"{API}/enquiries/{enquiry_id}", headers=sales))["next_follow_up_at"]) == next_at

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
    assert submitted["submitted_by_user_id"] == sales_id and submitted["submitted_by_name"] == "Demo Sales"

    # DD-008: an approver cannot approve a quotation they submitted. A second quotation, submitted by the
    # Manager, needs another approver (the Admin is notified), then is cancelled so it doesn't stay open.
    own = _ok(client.post(f"{API}/quotations/", headers=manager, json={
        "enquiry_id": enquiry_id, "category": "Outright Sale", "subject": "Alternative: 10 sets, no chargers",
        "items": [{"description": "Walkie-talkie set", "quantity": 10, "rate": 2200}]}), 201)
    _ok(client.post(f"{API}/quotations/{own['quotation_id']}/status", headers=manager,
                    json={"status": "Pending Approval"}))
    refused = client.post(f"{API}/quotations/{own['quotation_id']}/approval", headers=manager,
                          json={"decision": "Approved"})
    assert refused.status_code == 403 and "another Sales Manager or Admin" in refused.json()["detail"]
    assert any(n["category"] == "quotation_approval" and n["entity_id"] == own["quotation_id"]
               for n in _ok(client.get(f"{API}/notifications/", headers=admin)))
    assert not any(n["category"] == "quotation_approval" and n["entity_id"] == own["quotation_id"]
                   for n in _ok(client.get(f"{API}/notifications/", headers=manager)))
    _ok(client.post(f"{API}/quotations/{own['quotation_id']}/status", headers=manager,
                    json={"status": "Cancelled", "notes": "Customer wants chargers"}))
    assert enquiry_status() == "Quotation in Progress"

    # -- 6. Manager approves -----------------------------------------------------
    approved = _ok(client.post(f"{API}/quotations/{quotation_id}/approval", headers=manager,
                               json={"decision": "Approved", "comments": "Pricing OK"}))
    assert approved["approval_status"] == "Approved"
    shown = _ok(client.get(f"{API}/quotations/{quotation_id}", headers=sales))
    assert [(a["decision"], a["actor_name"]) for a in shown["approval_history"]] == [
        ("Submitted", "Demo Sales"), ("Approved", "Demo Sales Manager")]

    # -- 7. Mark sent --------------------------------------------------------------
    sent = _ok(client.post(f"{API}/quotations/{quotation_id}/sent", headers=sales, json={
        "recipient": "purchase@acme.example.com", "channel": "Email", "notes": "Sent with datasheet"}))
    assert sent["status"] == "Sent" and sent["channel"] == "Email"
    assert _ok(client.get(f"{API}/enquiries/{enquiry_id}", headers=sales))["status"] == "Quotation Sent"

    def quotation_follow_ups(qid, status="Scheduled"):
        return [a for a in _activities(client, sales, enquiry_id)
                if a["details"].get("quotation_id") == qid and a["status"] == status]
    # DD-007: sending scheduled a follow-up for this quotation (3 working days at 11:00 by default).
    first_follow_up = quotation_follow_ups(quotation_id)
    assert len(first_follow_up) == 1 and first_follow_up[0]["title"] == f"Quotation {quote['quotation_number']} follow-up"
    assert datetime.fromisoformat(sent["follow_up_at"]) == datetime.fromisoformat(first_follow_up[0]["starts_at"])
    assert datetime.fromisoformat(sent["next_follow_up_at"]) == datetime.fromisoformat(first_follow_up[0]["starts_at"])

    # -- 8. Customer responses: Negotiation, re-send, Won (DD-009) ----------------
    negotiating = _ok(client.post(f"{API}/quotations/{quotation_id}/customer-response", headers=sales,
                                  json={"outcome": "Negotiation", "notes": "Asked for a better rate on chargers"}))
    assert negotiating["quotation"]["status"] == "Under Negotiation"
    assert enquiry_status() == "Quotation Sent"
    assert [a["activity_id"] for a in quotation_follow_ups(quotation_id)] == [negotiating["follow_up_activity_id"]]
    assert len(quotation_follow_ups(quotation_id, "Cancelled")) == 1
    # F18: after negotiation the quotation shows the negotiation follow-up, not the original send date.
    shown = _ok(client.get(f"{API}/quotations/{quotation_id}", headers=sales))
    assert datetime.fromisoformat(shown["next_follow_up_at"]) == datetime.fromisoformat(
        quotation_follow_ups(quotation_id)[0]["starts_at"])
    # Negotiation is recorded once: it is not offered again while negotiating.
    assert client.post(f"{API}/quotations/{quotation_id}/customer-response", headers=sales,
                       json={"outcome": "Negotiation"}).status_code == 409

    resent = _ok(client.post(f"{API}/quotations/{quotation_id}/sent", headers=sales, json={
        "recipient": "purchase@acme.example.com", "channel": "WhatsApp", "notes": "Same rate, delivery in 7 days"}))
    assert resent["status"] == "Sent"
    assert len(quotation_follow_ups(quotation_id)) == 1  # the re-send replaced the negotiation follow-up

    won = _ok(client.post(f"{API}/quotations/{quotation_id}/customer-response", headers=sales,
                          json={"outcome": "Won", "notes": "Customer accepted by phone"}))
    assert won["quotation"]["status"] == "Won" and won["enquiry_marked_lost"] is False
    assert _ok(client.get(f"{API}/enquiries/{enquiry_id}", headers=sales))["status"] == "Customer Confirmed"
    assert quotation_follow_ups(quotation_id) == []  # nothing left to chase on a won quotation
    assert won["quotation"]["next_follow_up_at"] is None
    quote_history = _ok(client.get(f"{API}/quotations/{quotation_id}/history", headers=sales))
    assert [h["new_status"] for h in quote_history] == [
        "Draft", "Pending Approval", "Sent", "Under Negotiation", "Sent", "Won"]
    # F9: the send notes are in the history. F2: every row names its actor.
    assert quote_history[2]["note"] == "Sent via Email to purchase@acme.example.com — Sent with datasheet"
    assert quote_history[4]["note"] == "Sent via WhatsApp to purchase@acme.example.com — Same rate, delivery in 7 days"
    assert quote_history[3]["note"] == "Customer is negotiating. Asked for a better rate on chargers"
    assert {h["changed_by_name"] for h in quote_history} == {"Demo Sales"}

    # -- 9. Register PO/WO ---------------------------------------------------------
    po = _ok(client.post(f"{API}/orders/purchase-documents", headers=sales, json={
        "enquiry_id": enquiry_id, "quotation_id": quotation_id, "document_type": "PO",
        "document_number": f"PO-ACME-{run}", "document_date": now.date().isoformat(), "amount": "30090.00",
    }), 201)
    po_id = po["record_id"]
    assert po["status"] == "Registered"
    assert po["payload"]["amount_check"]["status"] == "matched"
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
    assert unlinked_po["payload"]["amount_check"]["status"] == "not_provided"
    assert client.post(f"{API}/orders/sor", headers=sales, json={
        "enquiry_id": enquiry_id, "purchase_document_id": unlinked_po["record_id"], "quotation_id": quotation_id,
        "items": [{"description": "Walkie-talkie set with charger", "quantity": 10, "rate": 2500}], **_delivery(),
    }).status_code == 400
    assert enquiry_status() == "PO Sent"

    # -- 10. Create SOR ------------------------------------------------------------
    sor_body = {"enquiry_id": enquiry_id, "purchase_document_id": po_id, "quotation_id": quotation_id,
                "items": [{"description": "Walkie-talkie set with charger", "quantity": 10, "rate": 2500}],
                "notes": "Deliver to Andheri site\nCall R. Mehta on arrival"}
    # F11: delivery date and address are required.
    assert client.post(f"{API}/orders/sor", headers=sales, json=sor_body).status_code == 422
    sor = _ok(client.post(f"{API}/orders/sor", headers=sales, json={**sor_body, **_delivery()}), 201)
    sor_id = sor["record_id"]
    item_id = sor["payload"]["items"][0]["item_id"]
    assert sor["status"] == "Pending Review"
    assert sor["payload"]["delivery_address"] == "Acme Andheri, Andheri East, Mumbai"
    assert sor["payload"]["payment_terms"] == "100% against delivery"
    assert sor["payload"]["notes"] == "Deliver to Andheri site\nCall R. Mehta on arrival"
    # F12: the SOR carries the quotation totals (basic 25000, total 30090) and the PO amount.
    assert sor["payload"]["quotation_totals"]["subtotal"] == "25000.00"
    assert sor["payload"]["quotation_totals"]["total_amount"] == "30090.00"
    assert sor["payload"]["purchase_document_amount"] == "30090.00"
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
    # F2: the Store login sees the Sales user's name, not an id.
    assert next(row for row in queue if row["record_id"] == sor_id)["created_by_name"] == "Demo Sales"
    # A rejection needs category, remarks and at least one affected item.
    assert client.post(f"{API}/orders/sor/{sor_id}/review", headers=store, json={
        "decision": "Rejected", "rejection_category": "Pricing", "remarks": "Rate differs from PO"}).status_code == 422
    rejected = _ok(client.post(f"{API}/orders/sor/{sor_id}/review", headers=store, json={
        "decision": "Rejected", "rejection_category": "Pricing", "remarks": "Rate differs from PO",
        "affected_items": [item_id]}))
    assert rejected["status"] == "Rejected"
    assert rejected["created_by_name"] == "Demo Sales"
    assert rejected["payload"]["review_history"][0]["actor_name"] == "Demo Store Team"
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
        "notes": "Rate confirmed against PO", **_delivery(10),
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
    assert reviewed["created_by_name"] == "Demo Sales"
    assert client.post(f"{API}/orders/sor/{sor_id}/review", headers=store,
                       json={"decision": "Approved"}).status_code == 409
    sales_inbox = _ok(client.get(f"{API}/notifications/", headers=sales))
    assert any(n["category"] == "sor_review" and n["entity_id"] == sor_id for n in sales_inbox)
    assert enquiry_status() == "Won"

    # -- 13. Partial delivery, then final delivery -------------------------------
    partial = _ok(client.post(f"{API}/orders/sor/{sor_id}/deliveries", headers=store, json={
        "delivered_at": now.date().isoformat(), "quantities": {item_id: 4}, "remarks": "First lot"}), 201)
    assert partial["status"] == "Partially Delivered"
    assert partial["created_by_name"] == "Demo Sales"
    assert partial["payload"]["deliveries"][0]["actor_name"] == "Demo Store Team"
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
    order_history = _ok(client.get(f"{API}/orders/{sor_id}/history", headers=store))
    actions = [row["action"] for row in order_history]
    assert actions == ["created", "sor_reviewed", "delivery_recorded", "delivery_recorded"]
    assert [row["actor_name"] for row in order_history] == ["Demo Sales", "Demo Store Team", "Demo Store Team",
                                                            "Demo Store Team"]
    delivered_sor = next(row for row in _ok(client.get(f"{API}/orders/sor", headers=store)) if row["record_id"] == sor_id)
    assert delivered_sor["payload"]["review_history"][0]["actor_name"] == "Demo Store Team"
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
    assert history[0]["changed_by_name"] == "Demo Sales Manager" and history[-1]["changed_by_name"] == "Demo Store Team"
    assert any(n["category"] == "delivery" and n["entity_id"] == sor_id
               for n in _ok(client.get(f"{API}/notifications/", headers=sales)))


def test_revision_request_and_lost_outcomes(e2e_client, e2e_database_url):
    """DD-009: Revision Requested supersedes the quotation and creates a Draft revision plus a task.
    Lost closes the enquiry only when no other quotation on it is still open."""
    client = e2e_client
    users = _setup_users(client, e2e_database_url, uuid4().hex[:8])
    admin, manager, sales = (users[k]["headers"] for k in ("admin", "manager", "sales"))

    enquiry_id = _ok(client.post(f"{API}/enquiries/", headers=manager, json={
        "customer_name": "Sunrise Logistics", "phone_country_code": "+91", "phone": "98200 11111", "email": "buyer@example.com", "address": "Bhiwandi, Thane",
        "enquiry_type": "New Client", "enquiry_category": "Outright Sale", "requirement": "20 radios"}), 201)["enquiry_id"]
    _ok(client.patch(f"{API}/enquiries/{enquiry_id}/assign", headers=manager,
                     json={"assigned_to_user_id": users["sales"]["id"]}))

    def create_quote(subject, rate):
        return _ok(client.post(f"{API}/quotations/", headers=sales, json={
            "enquiry_id": enquiry_id, "category": "Outright Sale", "subject": subject,
            "items": [{"description": "Radio", "quantity": 20, "rate": rate}]}), 201)

    def approve_and_send(qid):
        _ok(client.post(f"{API}/quotations/{qid}/status", headers=sales, json={"status": "Pending Approval"}))
        _ok(client.post(f"{API}/quotations/{qid}/approval", headers=manager, json={"decision": "Approved"}))
        return _ok(client.post(f"{API}/quotations/{qid}/sent", headers=sales, json={"recipient": "buyer@sunrise.example"}))

    def enquiry():
        return _ok(client.get(f"{API}/enquiries/{enquiry_id}", headers=sales))

    first = create_quote("20 radios", 7250)
    approve_and_send(first["quotation_id"])

    # -- Revision Requested -------------------------------------------------------
    revised = _ok(client.post(f"{API}/quotations/{first['quotation_id']}/customer-response", headers=sales, json={
        "outcome": "Revision Requested", "revision_details": "Quote 25 radios instead of 20"}))
    revision = revised["revision"]
    assert revised["quotation"]["status"] == "Superseded"
    assert revision["status"] == "Draft" and revision["quotation_number"] == f"{first['quotation_number']}-R1"
    assert revision["revision_reason"] == "Customer requested: Quote 25 radios instead of 20"
    tasks = [a for a in _activities(client, sales, enquiry_id) if a["status"] == "Scheduled"]
    assert [a["title"] for a in tasks] == [f"Prepare revision {revision['quotation_number']}"]
    history = _ok(client.get(f"{API}/quotations/{first['quotation_id']}/history", headers=sales))
    assert history[-1]["note"] == (f"Superseded by {revision['quotation_number']}. "
                                   "Customer requested a revision: Quote 25 radios instead of 20")
    assert enquiry()["status"] == "Quotation Sent"

    # The revision is Draft and goes through approval again (DD-004).
    assert client.post(f"{API}/quotations/{revision['quotation_id']}/sent", headers=sales,
                       json={"recipient": "buyer@sunrise.example"}).status_code == 409

    # F19: the Draft revision is edited in place with the full body the Edit page sends
    # (QuotationEditPage.save). First save with a second item, then remove it, as in the
    # QT-202612-E87423 report. 25 x 7250 = 181250, + 18% GST = 213875.
    def form_body(items):
        return {"subject": "25 radios", "validity_days": 45, "tax_percent": 18, "tax_type": "GST",
                "freight": 0, "security_deposit": 0,
                "terms": ["Delivery within 2 weeks", "Payment 100% advance"],
                "scope_clauses": ["Programming of all radios"],
                "items": [{"description": d, "product_code": None, "quantity": q, "unit": "Nos",
                           "rate": r, "duration": "1", "position": n} for n, (d, q, r) in enumerate(items, 1)]}

    radio, charger = ("Radio", "25", "7250"), ("Charger", "5", "900")
    two = _ok(client.patch(f"{API}/quotations/{revision['quotation_id']}", headers=sales,
                           json=form_body([radio, charger])))
    assert [i["description"] for i in two["items"]] == ["Radio", "Charger"]
    edited = _ok(client.patch(f"{API}/quotations/{revision['quotation_id']}", headers=sales,
                              json=form_body([radio])))
    assert edited["subject"] == "25 radios" and float(edited["total_amount"]) == 213875.00
    assert [float(i["quantity"]) for i in edited["items"]] == [25.0]
    assert edited["terms"] == ["Delivery within 2 weeks", "Payment 100% advance"]
    assert edited["scope_clauses"] == [{"text": "Programming of all radios"}]
    assert edited["validity_days"] == 45
    assert date.fromisoformat(str(edited["valid_until"])[:10]) == (
        date.fromisoformat(str(edited["quotation_date"])[:10]) + timedelta(days=45))
    # The superseded original is not the latest revision (and not Draft), so it can't be edited.
    assert client.patch(f"{API}/quotations/{first['quotation_id']}", headers=sales,
                        json={"subject": "x"}).status_code == 409
    approve_and_send(revision["quotation_id"])

    # -- Lost while another quotation is open: enquiry stays open -----------------
    alternative = create_quote("20 radios, refurbished", 5900)
    lost = _ok(client.post(f"{API}/quotations/{revision['quotation_id']}/customer-response", headers=sales, json={
        "outcome": "Lost", "lost_reason": "Price Too High", "lost_reason_details": "Competitor 12% cheaper"}))
    assert lost["quotation"]["status"] == "Lost" and lost["enquiry_marked_lost"] is False
    assert enquiry()["status"] == "Quotation Sent"
    note = _ok(client.get(f"{API}/quotations/{revision['quotation_id']}/history", headers=sales))[-1]["note"]
    assert note == (f"Customer rejected – Price Too High: Competitor 12% cheaper. "
                    f"Enquiry kept open: {alternative['quotation_number']} still open")

    # -- Lost on the last open quotation: enquiry becomes Lost --------------------
    approve_and_send(alternative["quotation_id"])
    lost = _ok(client.post(f"{API}/quotations/{alternative['quotation_id']}/customer-response", headers=sales, json={
        "outcome": "Lost", "lost_reason": "Budget Not Available", "lost_reason_details": "Project on hold till April",
        "notes": "Call again in April"}))
    assert lost["enquiry_marked_lost"] is True
    closed = enquiry()
    assert closed["status"] == "Lost" and closed["lost_reason"] == "Budget Not Available"
    assert closed["next_follow_up_at"] is None  # its quotation follow-ups were cancelled
    assert [a for a in _activities(client, sales, enquiry_id) if a["status"] == "Scheduled"] == []
    cycles = _ok(client.get(f"{API}/enquiries/{enquiry_id}/lost-cycles", headers=manager))
    assert [(c["lost_reason"], c["lost_by_name"]) for c in cycles] == [("Budget Not Available", "Demo Sales")]
    last = _ok(client.get(f"{API}/enquiries/{enquiry_id}/status-history", headers=manager))[-1]
    assert (last["previous_status"], last["new_status"], last["source"], last["changed_by_name"]) == (
        "Quotation Sent", "Lost", "marked_lost", "Demo Sales")
    # Lost is closed: it can't be recorded twice.
    assert client.post(f"{API}/quotations/{alternative['quotation_id']}/customer-response", headers=sales, json={
        "outcome": "Won"}).status_code == 409
    # The Admin can reopen it as usual.
    assert admin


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


def test_store_manager_manages_products(e2e_client, e2e_database_url):
    """DD-010: Store Manager creates, edits, deactivates and imports products, and every
    change is audited. Sales gets 403 on product routes."""
    import io
    from openpyxl import Workbook
    from app.modules.products.service import COLUMNS

    client, run = e2e_client, uuid4().hex[:8]
    users = _setup_users(client, e2e_database_url, run)
    store_manager, sales = users["store_manager"]["headers"], users["sales"]["headers"]

    categories = _ok(client.get(f"{API}/products/categories", headers=store_manager))
    handset = next(c["category_id"] for c in categories if c["name"] == "Handset")
    body = {"category_id": handset, "brand": "Kenwood", "model_number": f"K90T-{run}", "name": "Kenwood K90T"}
    assert client.post(f"{API}/products", headers=sales, json=body).status_code == 403
    assert client.get(f"{API}/products", headers=sales).status_code == 403

    product = _ok(client.post(f"{API}/products", headers=store_manager, json=body), 201)
    assert product["sale_price_missing"] and product["gst_rate"] == 18
    assert client.post(f"{API}/products", headers=store_manager, json=body).status_code == 409
    pid = product["product_id"]
    assert _ok(client.patch(f"{API}/products/{pid}", headers=store_manager, json={"sale_price": 12500}))["sale_price"] == 12500
    assert _ok(client.post(f"{API}/products/{pid}/deactivate", headers=store_manager))["active"] is False
    found = _ok(client.get(f"{API}/products", headers=store_manager, params={"q": run, "active": False}))
    assert [p["product_id"] for p in found["items"]] == [pid]

    # Import: upsert the existing product by brand + model (case-insensitive) and create a new one.
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(COLUMNS)
    sheet.append(["Handset", "KENWOOD", f"k90t-{run}", "Kenwood K90T", None, None, None, 900, None, None, "Yes"])
    sheet.append(["Handset", "Motorola", f"R7-{run}", "Motorola R7", None, None, None, None, None, None, None])
    data = io.BytesIO()
    workbook.save(data)

    def upload(dry_run):
        return _ok(client.post(f"{API}/products/import", headers=store_manager, params={"dry_run": dry_run},
                               files={"file": ("p.xlsx", data.getvalue(), "application/octet-stream")}))

    assert upload(True)["summary"] == {"create": 1, "update": 1, "error": 0}
    assert _ok(client.get(f"{API}/products/{pid}", headers=store_manager))["rental_price"] is None  # dry run
    result = upload(False)
    assert result["saved"]
    updated = _ok(client.get(f"{API}/products/{pid}", headers=store_manager))
    assert (updated["brand"], updated["sale_price"], updated["rental_price"], updated["active"]) == (
        "Kenwood", 12500, 900, True)  # blank sale_price kept, stored casing kept
    history = _ok(client.get(f"{API}/products/{pid}/history", headers=store_manager))
    assert [h["action"] for h in history] == ["imported_update", "deactivated", "updated", "created"]
    assert history[2]["before_data"] == {"sale_price": None} and history[2]["actor_name"] == "Demo Store Manager"
    # Idempotent: a second import changes nothing and creates no duplicate.
    assert upload(True)["summary"] == {"create": 0, "update": 2, "error": 0}


def test_sales_picks_products_into_a_quotation(e2e_client, e2e_database_url):
    """Phase 2: Sales searches active products (prefix matches first) and saves a quotation
    whose line carries product_id. A revision keeps the link."""
    client, run = e2e_client, uuid4().hex[:6].upper()
    users = _setup_users(client, e2e_database_url, run.lower())
    store_manager, manager, sales = (users[k]["headers"] for k in ("store_manager", "manager", "sales"))

    handset = next(c["category_id"] for c in _ok(client.get(f"{API}/products/categories", headers=sales))
                   if c["name"] == "Handset")

    def product(model, **extra):
        return _ok(client.post(f"{API}/products", headers=store_manager, json={
            "category_id": handset, "brand": "Kenwood", "model_number": model, "name": f"Kenwood {model}",
            **extra}), 201)

    # The run id keeps these products apart from other runs on the same database.
    priced = product(f"Q{run}K90T", sale_price=12500, rental_price=900)
    unpriced = product(f"XQ{run}K9")
    inactive = product(f"Q{run}K95")
    _ok(client.post(f"{API}/products/{inactive['product_id']}/deactivate", headers=store_manager))

    # "q…k9" is a prefix of Q…K90T and only a substring of XQ…K9. The inactive Q…K95 is left out.
    found = _ok(client.get(f"{API}/products/search", headers=sales,
                           params={"q": f"q{run.lower()}k9", "category_id": handset}))
    assert [p["product_id"] for p in found] == [priced["product_id"], unpriced["product_id"]]
    assert found[1]["sale_price_missing"] is True and found[0]["rental_price"] == 900
    assert client.get(f"{API}/products/search", headers=users["store"]["headers"]).status_code == 403

    enquiry_id = _ok(client.post(f"{API}/enquiries/", headers=manager, json={
        "customer_name": "Harbour Port", "phone_country_code": "+91", "phone": "98200 22222", "email": "buyer@example.com", "enquiry_type": "New Client",
        "enquiry_category": "Rental", "requirement": "10 radios on rent"}), 201)["enquiry_id"]
    _ok(client.patch(f"{API}/enquiries/{enquiry_id}/assign", headers=manager,
                     json={"assigned_to_user_id": users["sales"]["id"]}))
    quotation = _ok(client.post(f"{API}/quotations/", headers=sales, json={
        "enquiry_id": enquiry_id, "category": "Rental", "subject": "10 radios on rent",
        "items": [
            {"description": priced["name"], "product_id": priced["product_id"],
             "product_code": priced["product_code"], "quantity": 10, "rate": 900, "duration": 12, "position": 1},
            {"description": "Installation (free text)", "quantity": 1, "rate": 5000, "position": 2},
        ]}), 201)
    items = sorted(quotation["items"], key=lambda i: i["position"])
    assert [i["product_id"] for i in items] == [priced["product_id"], None]

    # Unknown products are refused.
    bad = client.post(f"{API}/quotations/", headers=sales, json={
        "enquiry_id": enquiry_id, "category": "Rental", "subject": "x",
        "items": [{"description": "x", "product_id": str(uuid4()), "quantity": 1, "rate": 1}]})
    assert bad.status_code == 422

    # A revision keeps the link.
    qid = quotation["quotation_id"]
    _ok(client.post(f"{API}/quotations/{qid}/status", headers=sales, json={"status": "Pending Approval"}))
    _ok(client.post(f"{API}/quotations/{qid}/approval", headers=manager, json={"decision": "Approved"}))
    _ok(client.post(f"{API}/quotations/{qid}/sent", headers=sales, json={"recipient": "buyer@harbour.example"}))
    revision = _ok(client.post(f"{API}/quotations/{qid}/customer-response", headers=sales, json={
        "outcome": "Revision Requested", "revision_details": "12 radios"}))["revision"]
    assert sorted(i["product_id"] or "" for i in revision["items"]) == sorted(["", priced["product_id"]])


def test_terms_engine_snapshot(e2e_client, e2e_database_url):
    """Phase 3 / DD-011: terms come from the Admin-managed master for the sale type plus the
    Payment/Billing presets, are snapshotted on the quotation, and later master edits never
    change it or its revisions. Draft edits are recorded in the history (F23)."""
    client, run = e2e_client, uuid4().hex[:6]
    users = _setup_users(client, e2e_database_url, run)
    admin, manager, sales = (users[k]["headers"] for k in ("admin", "manager", "sales"))

    # Migration 017 seeded the legacy Payment/Billing presets.
    payment = [o["term_value"] for o in _ok(client.get(f"{API}/quotation-terms/options", headers=sales,
                                                       params={"term_type": "Payment"}))]
    billing = [o["term_value"] for o in _ok(client.get(f"{API}/quotation-terms/options", headers=sales,
                                                       params={"term_type": "Billing"}))]
    assert "Advance" in payment and "End of Month" in billing

    # Only Admin manages the master.
    body = {"term_name": f"NAMC visits {run}", "term_text": f"Quarterly visits ({run}).",
            "applicable_namc": True, "display_order": 1}
    assert client.post(f"{API}/quotation-terms/master", headers=manager, json=body).status_code == 403
    term = _ok(client.post(f"{API}/quotation-terms/master", headers=admin, json=body), 201)
    assert client.post(f"{API}/quotation-terms/master", headers=admin, json=body).status_code == 409

    enquiry_id = _ok(client.post(f"{API}/enquiries/", headers=manager, json={
        "customer_name": "Terms Test Co", "phone_country_code": "+91", "phone": "98200 33333", "email": "buyer@example.com", "enquiry_type": "New Client",
        "enquiry_category": "NAMC", "requirement": "NAMC for 50 radios"}), 201)["enquiry_id"]
    _ok(client.patch(f"{API}/enquiries/{enquiry_id}/assign", headers=manager,
                     json={"assigned_to_user_id": users["sales"]["id"]}))

    preview = _ok(client.post(f"{API}/quotation-terms/preview", headers=sales, json={
        "category": "NAMC", "payment_terms": "Advance", "billing_terms": "End of Month"}))
    texts = [t["text"] for t in preview]
    assert f"Quarterly visits ({run})." in texts and texts[-2:] == ["Payment: Advance.", "Billing: End of Month."]

    quote = _ok(client.post(f"{API}/quotations/", headers=sales, json={
        "enquiry_id": enquiry_id, "category": "NAMC", "subject": "NAMC", "payment_terms": "Advance",
        "billing_terms": "End of Month", "items": [{"description": "NAMC per radio", "quantity": 50, "rate": 400}]}), 201)
    qid = quote["quotation_id"]
    assert quote["terms"] == texts
    assert quote["master_terms_snapshot"]["terms"][0]["sequence"] == 1

    # F23: a draft edit is recorded with old and new values.
    _ok(client.patch(f"{API}/quotations/{qid}", headers=sales, json={"validity_days": 45}))
    edit = _ok(client.get(f"{API}/quotations/{qid}/history", headers=sales))[-1]
    assert edit["new_status"] == "Draft" and edit["changes"] == [{"field": "validity_days", "old": "30", "new": "45"}]

    # Admin edits the clause: the existing quotation is unchanged.
    _ok(client.put(f"{API}/quotation-terms/master/{term['term_id']}", headers=admin,
                   json={**body, "term_text": f"Monthly visits ({run})."}))
    assert _ok(client.get(f"{API}/quotations/{qid}", headers=sales))["terms"] == texts

    # The revision keeps the snapshot too.
    _ok(client.post(f"{API}/quotations/{qid}/status", headers=sales, json={"status": "Pending Approval"}))
    _ok(client.post(f"{API}/quotations/{qid}/approval", headers=manager, json={"decision": "Approved"}))
    _ok(client.post(f"{API}/quotations/{qid}/sent", headers=sales, json={"recipient": "buyer@terms.example"}))
    revision = _ok(client.post(f"{API}/quotations/{qid}/customer-response", headers=sales, json={
        "outcome": "Revision Requested", "revision_details": "60 radios"}))["revision"]
    assert revision["terms"] == texts and revision["payment_terms"] == "Advance"

    # Deactivated, never deleted. The audit holds every change.
    _ok(client.post(f"{API}/quotation-terms/master/{term['term_id']}/deactivate", headers=admin))
    history = _ok(client.get(f"{API}/quotation-terms/master/{term['term_id']}/history", headers=admin))
    assert [h["action"] for h in history] == ["created", "updated", "deactivated"]
    assert f"Quarterly visits ({run})." not in [
        t["text"] for t in _ok(client.post(f"{API}/quotation-terms/preview", headers=sales, json={"category": "NAMC"}))]


def test_contact_numbers_hsn_sac_and_quotation_signature(e2e_client, e2e_database_url):
    """Phase 5a (DD-014): users keep a mobile / tel (own via /auth/me, others by Admin),
    products carry HSN / SAC codes, and a quotation snapshots its sender's signature,
    refreshed from the creator's profile only on the creator's own draft saves (Phase 6a)."""
    client, run = e2e_client, uuid4().hex[:6].upper()
    users = _setup_users(client, e2e_database_url, run.lower())
    admin, manager, sales = (users[k]["headers"] for k in ("admin", "manager", "sales"))

    me = _ok(client.patch(f"{API}/auth/me", headers=sales, json={"mobile": "8108100693"}))
    assert me["mobile"] == "8108100693" and me["tel"] is None
    assert _ok(client.get(f"{API}/auth/me", headers=sales))["mobile"] == "8108100693"
    assert client.patch(f"{API}/auth/users/{users['sales']['id']}", headers=manager,
                        json={"tel": "1"}).status_code == 403
    _ok(client.patch(f"{API}/auth/users/{users['sales']['id']}", headers=admin,
                     json={"tel": "+91 22 27895038 / 39"}))
    listed = next(u for u in _ok(client.get(f"{API}/auth/users", headers=admin)) if u["user_id"] == users["sales"]["id"])
    assert listed["tel"] == "+91 22 27895038 / 39"

    accessory = next(c["category_id"] for c in _ok(client.get(f"{API}/products/categories", headers=sales))
                     if c["name"] == "Accessory")
    product = _ok(client.post(f"{API}/products", headers=users["store_manager"]["headers"], json={
        "category_id": accessory, "brand": "Generic", "model_number": f"RF{run}", "name": "RF Cable",
        "unit": "Mtrs", "sale_price": 395, "hsn_code": "85442010"}), 201)
    found = _ok(client.get(f"{API}/products/search", headers=sales, params={"q": f"rf{run.lower()}"}))
    assert found[0]["hsn_code"] == "85442010" and found[0]["sac_code"] is None

    enquiry_id = _ok(client.post(f"{API}/enquiries/", headers=manager, json={
        "customer_name": "Zen Atlantis", "phone_country_code": "+91", "phone": "98200 33333", "email": "buyer@example.com", "enquiry_type": "New Client",
        "enquiry_category": "Outright Sale", "requirement": "RF cable"}), 201)["enquiry_id"]
    _ok(client.patch(f"{API}/enquiries/{enquiry_id}/assign", headers=manager,
                     json={"assigned_to_user_id": users["sales"]["id"]}))
    quotation = _ok(client.post(f"{API}/quotations/", headers=sales, json={
        "enquiry_id": enquiry_id, "category": "Outright Sale", "subject": "RF cable",
        "items": [{"description": "RF Cable", "product_id": product["product_id"], "quantity": 300,
                   "unit": "Mtrs", "rate": 395}]}), 201)
    assert (quotation["sender_name"], quotation["sender_mobile"], quotation["sender_tel"]) == (
        "Demo Sales", "8108100693", "+91 22 27895038 / 39")
    assert "We take this opportunity to thank you" in quotation["body_text"]

    # A draft save picks up the creator's new number.
    _ok(client.patch(f"{API}/auth/me", headers=sales, json={"mobile": "9999999999"}))
    edited = _ok(client.patch(f"{API}/quotations/{quotation['quotation_id']}", headers=sales,
                              json={"validity_days": 45}))
    assert edited["sender_mobile"] == "9999999999"
    draft = _ok(client.get(f"{API}/quotations/{quotation['quotation_id']}/email-draft", headers=sales))
    assert draft["body"].endswith("Demo Sales\nMob. No: 9999999999\nTel No. +91 22 27895038 / 39")

    # Phase 6a: a Sales Manager's draft save never changes the sender.
    managed = _ok(client.patch(f"{API}/quotations/{quotation['quotation_id']}", headers=manager,
                               json={"validity_days": 60}))
    assert (managed["sender_name"], managed["sender_mobile"]) == ("Demo Sales", "9999999999")


def test_two_part_quotation(e2e_client, e2e_database_url):
    """Phase 5b (DD-014): Part A Outright (two groups) + Part B Rental, per-part totals and
    snapshots, a parts draft edit with history, approval on the overall total, and a
    revision that copies every part. Mirrors Postman demo steps 24-25."""
    client, run = e2e_client, uuid4().hex[:6].upper()
    users = _setup_users(client, e2e_database_url, run.lower())
    manager, sales = users["manager"]["headers"], users["sales"]["headers"]

    enquiry_id = _ok(client.post(f"{API}/enquiries/", headers=manager, json={
        "customer_name": "Zen Atlantis", "company_name": "Zen Atlantis", "phone_country_code": "+91", "phone": "98200 11111", "email": "buyer@example.com",
        "enquiry_type": "New Client", "enquiry_category": "Rental",
        "requirement": "Walkie-talkie, Base Station & Amplifier"}), 201)["enquiry_id"]
    _ok(client.patch(f"{API}/enquiries/{enquiry_id}/assign", headers=manager,
                     json={"assigned_to_user_id": users["sales"]["id"]}))
    outright = {"category": "Outright Sale", "title": "Outright offer for accessories",
                "groups": [{"group_no": 1, "title": "Base Station items"}, {"group_no": 2, "title": "Amplifier items"}],
                "items": [
                    {"description": "Antenna for Base Station", "quantity": 1, "rate": 4200, "group_no": 1,
                     "hsn_code": "852560111", "remark": "Cannot be reused."},
                    {"description": "Installation charges for Amplifier", "quantity": 2, "rate": 10000,
                     "group_no": 2, "sac_code": "998716"}]}
    rental = {"category": "Rental", "title": "Rental offer for Walkie-talkie and Amplifier",
              "note": "Please note that the above offer is for Rental only.", "security_deposit": 1000,
              "items": [
                  {"description": "Rental Charges for Walkie-talkie", "quantity": 2, "rate": 900, "duration": 12},
                  {"description": "Rental Charges for Special Amplifier", "quantity": 2, "rate": 3000, "duration": 12,
                   "locations": ["Basement 1 = 01 No.", "Terrace = 01 No."]}]}
    q = _ok(client.post(f"{API}/quotations/", headers=sales, json={
        "enquiry_id": enquiry_id, "subject": "Two-part offer", "parts": [outright, rental]}), 201)
    qid = q["quotation_id"]
    a, b = q["parts"]
    assert (a["letter"], a["category"], a["show_tax"], b["letter"], b["show_tax"]) == ("A", "Outright Sale", False, "B", True)
    assert a["item_numbers"] == ["1a.", "2a."] and b["item_numbers"] == ["01.", "02."]
    assert float(a["total_amount"]) == 28556 and float(b["total_basic_amount"]) == 94600
    assert float(b["total_amount"]) == 94600 + 16848
    assert float(q["total_amount"]) == 28556 + 111448 and q["category"] == "Outright Sale"
    assert len(b["scope_clauses"]) == 25 and a["scope_clauses"] == []  # deposit clause on the Rental part
    assert b["items"][1]["locations"] == ["Basement 1 = 01 No.", "Terrace = 01 No."]
    assert a["items"][0]["hsn_code"] == "852560111" and a["groups"][1]["title"] == "Amplifier items"
    assert [i["part_letter"] for i in q["items"]] == ["A", "A", "B", "B"]

    # A flat part edit is refused on a multi-part draft. A parts edit keeps the snapshots.
    assert client.patch(f"{API}/quotations/{qid}", headers=sales, json={"freight": 10}).status_code == 422
    edited = _ok(client.patch(f"{API}/quotations/{qid}", headers=sales, json={"parts": [
        {"part_id": a["part_id"], **outright},
        {"part_id": b["part_id"], **rental, "note": "Airtime is offered separately."}]}))
    assert [p["part_id"] for p in edited["parts"]] == [a["part_id"], b["part_id"]]
    assert edited["parts"][1]["scope_clauses"] == b["scope_clauses"] and edited["parts"][1]["terms"] == b["terms"]
    history = _ok(client.get(f"{API}/quotations/{qid}/history", headers=sales))
    edit = next(h for h in history if (h.get("note") or "").startswith("Draft edited"))
    assert [c["field"] for c in edit["changes"]] == ["part_B.note"]

    # Approval, send and a revision that copies both parts with their snapshots.
    _ok(client.post(f"{API}/quotations/{qid}/status", headers=sales, json={"status": "Pending Approval"}))
    _ok(client.post(f"{API}/quotations/{qid}/approval", headers=manager, json={"decision": "Approved"}))
    _ok(client.post(f"{API}/quotations/{qid}/sent", headers=sales, json={"recipient": "buyer@zen.example"}))
    revision = _ok(client.post(f"{API}/quotations/{qid}/customer-response", headers=sales, json={
        "outcome": "Revision Requested", "revision_details": "Fewer radios"}))["revision"]
    ra, rb = revision["parts"]
    assert {ra["part_id"], rb["part_id"]}.isdisjoint({a["part_id"], b["part_id"]})
    assert (ra["title"], rb["note"]) == (a["title"], "Airtime is offered separately.")
    assert rb["scope_clauses"] == b["scope_clauses"] and rb["master_terms_snapshot"] == b["master_terms_snapshot"]
    assert float(revision["total_amount"]) == float(q["total_amount"]) and len(revision["items"]) == 4
