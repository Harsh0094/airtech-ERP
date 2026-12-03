"""Regression tests for Batch 1 of docs/OLD_VS_NEW.md ("Current code still out of line").

- Approval decisions call _assert_quote_access.
- Under Negotiation -> Sent needs no new approval because only Draft is editable (DD-004).
- An SOR uses the PO/WO's quotation or its latest revision.
- Store roles are limited to SOR-linked enquiries/quotations and Accounts is read-only (DD-005).
(PBKDF2 is in test_password_compat.py and the status CHECK in test_migration_check_constraints.py.)
"""
from datetime import date, timedelta
from types import SimpleNamespace
from uuid import UUID

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints import enquiries as enquiry_endpoints
from app.api.v1.endpoints import quotations as quotation_endpoints
from app.modules.attachments import service as attachment_service
from app.modules.enquiries import service as enquiry_service
from app.modules.quotations import service as quotation_service
from app.modules.quotations.schemas import QuotationDraftUpdate, SentConfirmation, StatusChange
from app.modules.sales_orders import service as order_service
from app.modules.sales_orders.schemas import SorCreate

API = "/api/v1"
ENQ = "11111111-1111-1111-1111-111111111111"
OTHER_ENQ = "22222222-2222-2222-2222-222222222222"
Q_ORIG = "aaaaaaaa-0000-0000-0000-000000000000"
Q_R1 = "aaaaaaaa-0000-0000-0000-000000000001"
Q_R2 = "aaaaaaaa-0000-0000-0000-000000000002"
Q_OTHER = "bbbbbbbb-0000-0000-0000-000000000000"
PO = "cccccccc-0000-0000-0000-000000000000"
ADMIN = {"user_id": "00000000-0000-0000-0000-000000000001", "role": "Admin", "name": "A"}


class Result:
    def __init__(self, rows=(), scalar=None):
        self._rows = list(rows)
        self._scalar = scalar

    def mappings(self):
        return self

    def first(self):
        return self._rows[0] if self._rows else None

    def all(self):
        return list(self._rows)

    def __iter__(self):
        return iter(self._rows)

    def scalars(self):
        return iter([])

    def scalar_one_or_none(self):
        return self._scalar

    def scalar_one(self):
        return self._scalar

    def scalar(self):
        return self._scalar


class ScriptedDB:
    """Answers each statement with the first handler whose SQL fragment matches."""

    def __init__(self, handlers=()):
        self.handlers = list(handlers)
        self.statements = []
        self.commits = 0

    def execute(self, statement, params=None):
        sql, params = str(statement), params or {}
        self.statements.append((sql, params))
        for fragment, answer in self.handlers:
            if fragment in sql:
                return answer(params) if callable(answer) else answer
        return Result()

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass

    def close(self):
        pass


# ---------------------------------------------------------------------------
# Item 2: POST /quotations/{id}/approval calls _assert_quote_access
# ---------------------------------------------------------------------------

def test_approval_decision_checks_quotation_access(client_as, monkeypatch):
    checked, decided = [], []

    def deny(db, quotation_id, user):
        checked.append((quotation_id, user["role"]))
        raise HTTPException(404, "Quotation not found")

    monkeypatch.setattr(quotation_endpoints, "_assert_quote_access", deny)
    monkeypatch.setattr(quotation_endpoints.service, "decide_approval", lambda *a: decided.append(a))

    response = client_as("Sales Manager").post(f"{API}/quotations/{Q_ORIG}/approval",
                                               json={"decision": "Approved"})

    assert response.status_code == 404
    assert checked == [(Q_ORIG, "Sales Manager")]
    assert decided == []


# ---------------------------------------------------------------------------
# Item 3 / DD-004: Under Negotiation -> Sent, commercial changes only via revision
# ---------------------------------------------------------------------------

def _quote(status, approval_status="Approved", **extra):
    return {"quotation_id": Q_ORIG, "quotation_number": "QT-1", "enquiry_id": ENQ,
            "status": status, "approval_status": approval_status, **extra}


@pytest.mark.parametrize("status", ["Pending Approval", "Sent", "Under Negotiation", "Won"])
def test_only_draft_quotations_can_be_edited(fake_db, monkeypatch, status):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: _quote(status))

    with pytest.raises(HTTPException) as exc:
        quotation_service.update_draft(fake_db, Q_ORIG, QuotationDraftUpdate(freight=100), ADMIN)

    assert exc.value.status_code == 409
    assert fake_db.statements == []


def test_revision_from_under_negotiation_starts_as_draft_and_supersedes(fake_db, monkeypatch):
    original = _quote("Under Negotiation", category="Rental", subject="s", requirement="r",
                      validity_days=30, tax_percent=18, tax_type="GST", freight=0, security_deposit=0,
                      subtotal=0, taxable_amount=0, tax_amount=0, total_amount=0,
                      terms=[], scope_clauses=[], items=[])
    monkeypatch.setattr(quotation_service, "get_quotation",
                        lambda db, qid: original if qid == Q_ORIG else {"quotation_id": qid})

    quotation_service.create_revision(fake_db, Q_ORIG, ADMIN, "price change")

    insert = next(sql for sql, _ in fake_db.statements if "INSERT INTO quotations" in sql)
    assert "'Draft'" in insert
    assert any("status='Superseded'" in sql for sql, _ in fake_db.statements)


def test_draft_cannot_skip_approval_to_sent(fake_db, monkeypatch):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: _quote("Draft", "Not Submitted"))

    with pytest.raises(HTTPException) as exc:
        quotation_service.change_status(fake_db, Q_ORIG, StatusChange(status="Sent"), ADMIN)

    assert exc.value.status_code == 409


def test_under_negotiation_can_be_resent(fake_db, monkeypatch):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: _quote("Under Negotiation"))
    monkeypatch.setattr(quotation_service, "_history", lambda *a, **k: None)
    monkeypatch.setattr(quotation_service, "sync_enquiry_status", lambda *a, **k: None)

    quotation_service.change_status(fake_db, Q_ORIG, StatusChange(status="Sent"), ADMIN)
    quotation_service.confirm_sent(fake_db, Q_ORIG, SentConfirmation(recipient="a@b.test"), ADMIN)

    assert fake_db.commits == 2


# ---------------------------------------------------------------------------
# Item 4: SOR creation uses the PO/WO's quotation or its latest revision
# ---------------------------------------------------------------------------

QUOTES = {
    Q_ORIG: {"quotation_id": Q_ORIG, "quotation_number": "QT-2026-001", "enquiry_id": ENQ},
    Q_R1: {"quotation_id": Q_R1, "quotation_number": "QT-2026-001-R1", "enquiry_id": ENQ},
    Q_R2: {"quotation_id": Q_R2, "quotation_number": "QT-2026-001-R2", "enquiry_id": ENQ},
    Q_OTHER: {"quotation_id": Q_OTHER, "quotation_number": "QT-2026-002", "enquiry_id": ENQ},
}
LATEST = {Q_ORIG: False, Q_R1: False, Q_R2: True, Q_OTHER: True}


def _sor_setup(monkeypatch, po_quotation_id):
    doc = {"record_id": PO, "record_type": "purchase_document", "status": "Registered",
           "payload": {"enquiry_id": ENQ, "quotation_id": po_quotation_id}}
    monkeypatch.setattr(order_service, "_assert_enquiry_access", lambda *a: None)
    monkeypatch.setattr(order_service, "_row", lambda db, rid, kind=None, lock=False: doc if str(rid) == PO else None)
    monkeypatch.setattr(order_service, "sync_enquiry_status", lambda *a, **k: None)
    monkeypatch.setattr(order_service, "_save", lambda db, kind, status, payload, actor, parent=None: {
        "record_type": kind, "status": status, "payload": payload})
    monkeypatch.setattr(quotation_service, "get_quotation",
                        lambda db, qid: {**QUOTES[str(qid)], "is_latest_revision": LATEST[str(qid)]})

    def quotation_row(params):
        row = QUOTES.get(params["id"])
        return Result([row] if row else [])

    return ScriptedDB([("FROM quotations", quotation_row), ("SOR-", Result(scalar="SOR-2026-000001"))])


def _sor(quotation_id, enquiry_id=ENQ):
    return SorCreate(enquiry_id=UUID(enquiry_id), purchase_document_id=UUID(PO), quotation_id=UUID(quotation_id),
                     items=[{"description": "Radio", "quantity": 1, "rate": 10}],
                     delivery_date=date.today() + timedelta(days=7), delivery_address="Site, Pune")


@pytest.mark.parametrize("po_quote,sor_quote", [(Q_ORIG, Q_ORIG), (Q_R2, Q_R2), (Q_ORIG, Q_R2), (Q_R1, Q_R2)])
def test_sor_accepts_po_quotation_or_its_latest_revision(monkeypatch, po_quote, sor_quote):
    db = _sor_setup(monkeypatch, po_quote)

    row = order_service.create_sor(db, _sor(sor_quote), ADMIN)

    assert row["payload"]["quotation_id"] == sor_quote
    assert db.commits == 1


@pytest.mark.parametrize("po_quote,sor_quote", [
    (Q_ORIG, Q_OTHER),  # a different quotation family
    (Q_ORIG, Q_R1),     # an older revision, not the latest
    (Q_R2, Q_ORIG),     # back to the superseded original
])
def test_sor_rejects_quotation_not_linked_to_po(monkeypatch, po_quote, sor_quote):
    db = _sor_setup(monkeypatch, po_quote)

    with pytest.raises(HTTPException) as exc:
        order_service.create_sor(db, _sor(sor_quote), ADMIN)

    assert exc.value.status_code == 400
    assert "PO/WO" in exc.value.detail
    assert db.commits == 0


def test_sor_rejects_po_without_quotation(monkeypatch):
    db = _sor_setup(monkeypatch, None)

    with pytest.raises(HTTPException) as exc:
        order_service.create_sor(db, _sor(Q_ORIG), ADMIN)

    assert exc.value.status_code == 400
    assert "no linked quotation" in exc.value.detail


def test_sor_rejects_quotation_from_another_enquiry(monkeypatch):
    db = _sor_setup(monkeypatch, Q_ORIG)
    QUOTES_OTHER = {**QUOTES[Q_ORIG], "enquiry_id": OTHER_ENQ}
    db.handlers.insert(0, ("FROM quotations", Result([QUOTES_OTHER])))

    with pytest.raises(HTTPException) as exc:
        order_service.create_sor(db, _sor(Q_ORIG), ADMIN)

    assert exc.value.status_code == 400
    assert "different enquiry" in exc.value.detail


# ---------------------------------------------------------------------------
# Item 5 / DD-005: Store roles see SOR-linked records only, Accounts is read-only
# ---------------------------------------------------------------------------

STORE = ("Order / Store", "Store Team")


@pytest.mark.parametrize("role", STORE)
def test_store_enquiry_reads_are_limited_to_sor_linked(role):
    db = ScriptedDB()
    user = {"user_id": "u1", "role": role}

    enquiry_service.get_enquiries(db, current_user=user)
    enquiry_service.get_enquiry_by_id(db, ENQ, current_user=user)

    for sql, _ in db.statements:
        assert "sales_order_records" in sql and "record_type='sor'" in sql and "'enquiry_id'" in sql


@pytest.mark.parametrize("role", ["Admin", "Sales Manager", "Accounts", "SDE"])
def test_other_roles_enquiry_reads_are_not_store_scoped(role):
    db = ScriptedDB()
    enquiry_service.get_enquiries(db, current_user={"user_id": "u1", "role": role})
    assert "sales_order_records" not in db.statements[0][0]


@pytest.mark.parametrize("role", STORE)
def test_store_quotation_list_is_limited_to_sor_linked(role):
    db = ScriptedDB()
    quotation_service.list_quotations(db, actor={"user_id": "u1", "role": role})
    assert "sales_order_records" in db.statements[0][0] and "'quotation_id'" in db.statements[0][0]


@pytest.mark.parametrize("role", STORE)
def test_store_cannot_open_quotation_without_sor(role):
    db = ScriptedDB()  # no SOR row -> scalar_one_or_none() is None
    with pytest.raises(HTTPException) as exc:
        quotation_endpoints._assert_quote_access(db, Q_ORIG, {"user_id": "u1", "role": role})
    assert exc.value.status_code == 404
    assert "sales_order_records" in db.statements[0][0]


@pytest.mark.parametrize("role", STORE)
def test_store_can_open_quotation_linked_to_sor(role):
    db = ScriptedDB([("sales_order_records", Result(scalar=1))])
    quotation_endpoints._assert_quote_access(db, Q_ORIG, {"user_id": "u1", "role": role})


@pytest.mark.parametrize("role", STORE)
def test_store_reaches_enquiry_and_quotation_reads(client_as, monkeypatch, role):
    monkeypatch.setattr(enquiry_endpoints, "get_enquiries", lambda db, current_user: [])
    monkeypatch.setattr(quotation_endpoints.service, "list_quotations", lambda *a: [])
    client = client_as(role)

    assert client.get(f"{API}/enquiries/").status_code == 200
    assert client.get(f"{API}/quotations/").status_code == 200


@pytest.mark.parametrize("role", STORE)
@pytest.mark.parametrize("path", ["/customers/", f"/customers/{ENQ}", "/activities/"])
def test_store_cannot_read_customers_or_activities(client_as, role, path):
    assert client_as(role).get(f"{API}{path}").status_code == 403


def test_accounts_still_reads_enquiries(client_as, monkeypatch):
    monkeypatch.setattr(enquiry_endpoints, "get_enquiries", lambda db, current_user: [])
    assert client_as("Accounts").get(f"{API}/enquiries/").status_code == 200


def test_accounts_cannot_upload_attachments(monkeypatch):
    monkeypatch.setattr(attachment_service, "_enquiry_id", lambda *a: ENQ)
    accounts = {"user_id": "u1", "role": "Accounts"}

    with pytest.raises(HTTPException) as exc:
        attachment_service._authorize(SimpleNamespace(), "sor", PO, accounts, write=True)
    assert exc.value.status_code == 403
    assert "read-only" in exc.value.detail

    attachment_service._authorize(SimpleNamespace(), "sor", PO, accounts)  # reading still allowed


def _write_routes_with_roles():
    """Yield (methods, path, allowed_roles) for every write route in the endpoint modules."""
    import importlib
    import pkgutil

    import app.api.v1.endpoints as endpoints

    for info in pkgutil.iter_modules(endpoints.__path__):
        module = importlib.import_module(f"{endpoints.__name__}.{info.name}")
        router = getattr(module, "router", None)
        for route in getattr(router, "routes", []):
            methods = getattr(route, "methods", set()) or set()
            if not methods & {"POST", "PUT", "PATCH", "DELETE"}:
                continue
            for dependency in route.dependant.dependencies:
                for cell in getattr(dependency.call, "__closure__", None) or ():
                    value = cell.cell_contents
                    if isinstance(value, tuple) and value and all(isinstance(r, str) for r in value):
                        yield methods, route.path, value


def test_accounts_has_no_write_routes():
    """Accounts may appear only in read role tuples (DD-005). Notifications (own inbox and
    preferences) are exempt, and attachment uploads are refused in the service."""
    checked = 0
    for methods, path, roles in _write_routes_with_roles():
        checked += 1
        if path.startswith("/notifications") or path.startswith("/attachments") or path == "/auth/me":
            continue
        assert "Accounts" not in roles, f"{sorted(methods)} {path} allows Accounts"
    assert checked > 20, "role tuples were not found, so the check would be vacuous"
