"""Regression tests for Batch 2 of docs/ROADMAP.md (click-test findings F1-F9, F11-F14, F16).

Backend changes covered here:
- F2  actor names in history and audit responses
- F3  readable validation messages
- F4  configurable follow-up outcomes and suggested next date (DD-006)
- F5  follow-up scheduling (DD-007)
- F6  approver must differ from submitter (DD-008)
- F7  approved-but-unsent quotations counted separately
- F8  customer outcomes (DD-009)
- F9  send notes in quotation history
- F11 SOR delivery date, delivery address and payment terms
- F12 SOR quotation totals snapshot and PO/WO amount check
"""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.v1.endpoints import quotations as quotation_endpoints
from app.modules.activities import outcomes
from app.modules.activities import service as activity_service
from app.modules.activities.schemas import ActivityComplete
from app.modules.auth.names import UNKNOWN_USER, add_names
from app.modules.configuration.service import get_config_value
from app.modules.enquiries import service as enquiry_service
from app.modules.quotations import service as quotation_service
from app.modules.quotations.schemas import ApprovalDecision, CustomerResponse, SentConfirmation, StatusChange
from app.modules.reminders import service as reminder_service
from app.modules.reports import service as report_service
from app.modules.sales_orders import service as order_service
from app.modules.sales_orders.schemas import PurchaseDocumentCreate, SorCreate

API = "/api/v1"
IST = ZoneInfo("Asia/Kolkata")
ENQ = "11111111-1111-1111-1111-111111111111"
QID = "aaaaaaaa-0000-0000-0000-000000000000"
R1 = "aaaaaaaa-0000-0000-0000-000000000001"
ACT = "dddddddd-0000-0000-0000-000000000000"
PO = "cccccccc-0000-0000-0000-000000000000"
SALES_ID = "00000000-0000-0000-0000-00000000000a"
MANAGER_ID = "00000000-0000-0000-0000-00000000000b"
SALES = {"user_id": SALES_ID, "role": "Sales", "name": "Asha Sales"}
MANAGER = {"user_id": MANAGER_ID, "role": "Sales Manager", "name": "Mohan Manager"}


class Result:
    def __init__(self, rows=(), scalar=None, scalars=()):
        self._rows, self._scalar, self._scalars = list(rows), scalar, list(scalars)

    def mappings(self):
        return self

    def first(self):
        return self._rows[0] if self._rows else None

    def all(self):
        return list(self._rows)

    def __iter__(self):
        return iter(self._rows)

    def scalars(self):
        return iter(self._scalars)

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

    def sql(self, fragment):
        return [(sql, params) for sql, params in self.statements if fragment in sql]


USERS = ("FROM users WHERE CAST", Result(rows=[{"user_id": SALES_ID, "name": "Asha Sales"},
                                               {"user_id": MANAGER_ID, "name": "Mohan Manager"}]))


# ---------------------------------------------------------------------------
# F2: actor names
# ---------------------------------------------------------------------------

def test_add_names_fills_names_keeps_existing_and_marks_unknown():
    db = ScriptedDB([USERS])
    rows = [
        {"changed_by_user_id": SALES_ID},
        {"changed_by_user_id": "99999999-0000-0000-0000-000000000000"},
        {"changed_by_user_id": MANAGER_ID, "changed_by_name": "Stored Name"},
        {"changed_by_user_id": None},
    ]
    add_names(db, rows, ("changed_by_user_id",))
    assert [r["changed_by_name"] for r in rows] == ["Asha Sales", UNKNOWN_USER, "Stored Name", None]
    assert len(db.sql("FROM users")) == 1  # one lookup for all rows


def test_add_names_resolves_nested_entries():
    db = ScriptedDB([USERS])
    payload = {"review_history": [{"actor_id": MANAGER_ID}], "deliveries": [{"actor_id": SALES_ID}]}
    add_names(db, payload, (), {"review_history": ("actor_id",), "deliveries": ("actor_id",)})
    assert payload["review_history"][0]["actor_name"] == "Mohan Manager"
    assert payload["deliveries"][0]["actor_name"] == "Asha Sales"


def test_enquiry_status_history_returns_actor_names():
    db = ScriptedDB([
        ("FROM sales_enquiry_status_history", Result(rows=[
            {"previous_status": None, "new_status": "New", "changed_by_user_id": MANAGER_ID}])),
        USERS,
    ])
    rows = enquiry_service.enquiry_status_history(db, ENQ)
    assert rows[0]["changed_by_name"] == "Mohan Manager"


def test_enquiry_assignment_history_returns_all_three_names():
    db = ScriptedDB([
        ("FROM sales_enquiry_assignment_history", Result(rows=[
            {"previous_owner_id": None, "new_owner_id": SALES_ID, "assigned_by_user_id": MANAGER_ID}])),
        USERS,
    ])
    row = enquiry_service.enquiry_assignment_history(db, ENQ)[0]
    assert (row["previous_owner_name"], row["new_owner_name"], row["assigned_by_name"]) == (
        None, "Asha Sales", "Mohan Manager")


def test_order_history_and_sor_list_return_actor_names():
    sor = {"record_id": "s1", "record_type": "sor", "status": "Approved", "created_by": SALES_ID,
           "payload": {"enquiry_id": ENQ, "review_history": [{"actor_id": MANAGER_ID}], "deliveries": []}}
    db = ScriptedDB([
        ("FROM sales_order_audit", Result(rows=[{"action": "created", "actor_id": SALES_ID}])),
        ("FROM sales_order_records", Result(rows=[sor])),
        ("FROM sales_enquiries", Result(rows=[{"created_by_user_id": SALES_ID, "assigned_to_user_id": SALES_ID}])),
        USERS,
    ])
    assert order_service.record_history(db, "s1", MANAGER)[0]["actor_name"] == "Asha Sales"
    listed = order_service.list_records(db, "sor", actor=MANAGER)[0]
    assert listed["created_by_name"] == "Asha Sales"
    assert listed["payload"]["review_history"][0]["actor_name"] == "Mohan Manager"


def test_present_quotation_names_approvers_without_touching_stored_history():
    stored = [{"decision": "Submitted", "actor_id": SALES_ID}, {"decision": "Approved", "actor_id": MANAGER_ID}]
    q = {"quotation_id": QID, "approval_history": stored}
    shown = quotation_service.present_quotation(ScriptedDB([USERS]), q)
    assert [e["actor_name"] for e in shown["approval_history"]] == ["Asha Sales", "Mohan Manager"]
    assert (shown["submitted_by_user_id"], shown["submitted_by_name"]) == (SALES_ID, "Asha Sales")
    assert "actor_name" not in stored[0]  # the stored JSONB copy is not rewritten


def test_activity_list_returns_owner_and_completion_names():
    activity = {"activity_id": ACT, "owner_id": SALES_ID, "created_by": MANAGER_ID,
                "details": {"completion_history": [{"actor_id": SALES_ID}]}}
    db = ScriptedDB([("SELECT * FROM sales_activities", Result(rows=[activity])), USERS])
    item = activity_service.list_activities(db, MANAGER)[0]
    assert (item["owner_name"], item["created_by_name"]) == ("Asha Sales", "Mohan Manager")
    assert item["details"]["completion_history"][0]["actor_name"] == "Asha Sales"


# ---------------------------------------------------------------------------
# F3: readable validation messages
# ---------------------------------------------------------------------------

def test_activity_end_before_start_message_is_readable(client_as):
    response = client_as("Sales").post(f"{API}/activities/", json={
        "enquiry_id": ENQ, "activity_type": "Meeting", "title": "Demo",
        "starts_at": "2026-12-03T11:00:00+05:30", "ends_at": "2026-12-03T10:00:00+05:30"})
    assert response.status_code == 422
    assert "End time must be after the start time" in response.text
    assert "ends_at must be" not in response.text


# ---------------------------------------------------------------------------
# F4: configurable follow-up outcomes (DD-006)
# ---------------------------------------------------------------------------

def _config_db(value, effective_at=None):
    return ScriptedDB([("FROM sales_configuration", Result(rows=[{"value": value, "effective_at": effective_at}]))])


def test_outcome_defaults_when_config_missing(fake_db):
    config = outcomes.get_outcomes_config(fake_db)
    labels = [o["label"] for o in config["outcomes"]]
    assert labels == ["Interested – quotation requested", "Discussed, call back", "Not reachable",
                      "Quotation under review", "Negotiation in progress", "Not interested", "Other"]
    assert outcomes.find_outcome(config, "Not interested")["next_in_working_days"] is None


def test_outcome_defaults_when_config_invalid():
    assert outcomes.get_outcomes_config(_config_db({"outcomes": "nope"})) == outcomes.DEFAULT_FOLLOW_UP_OUTCOMES


def test_stored_outcomes_are_used():
    value = {"outcomes": [{"label": "Called", "next_in_working_days": 4}]}
    config = outcomes.get_outcomes_config(_config_db(value))
    assert [o["label"] for o in config["outcomes"]] == ["Called"]
    assert config["time_of_day"] == "11:00"


def test_config_value_with_future_effective_date_is_ignored():
    future = datetime.now(timezone.utc) + timedelta(days=1)
    assert get_config_value(_config_db({"x": 1}, future), "k", "default") == "default"
    past = datetime.now(timezone.utc) - timedelta(days=1)
    assert get_config_value(_config_db({"x": 1}, past), "k", "default") == {"x": 1}


def test_working_days_skip_sunday():
    saturday = datetime(2026, 12, 5, 10, 0, tzinfo=IST)
    result = outcomes.add_working_days(saturday, 1, [0, 1, 2, 3, 4, 5])
    assert result.astimezone(IST) == datetime(2026, 12, 7, 11, 0, tzinfo=IST)  # Monday 11:00
    assert result.tzinfo == timezone.utc


def test_zero_days_means_later_today_or_next_working_day():
    tuesday_morning = datetime(2026, 12, 1, 9, 0, tzinfo=IST)
    assert outcomes.add_working_days(tuesday_morning, 0, [0, 1, 2, 3, 4, 5]).astimezone(IST) == \
        datetime(2026, 12, 1, 11, 0, tzinfo=IST)
    saturday_evening = datetime(2026, 12, 5, 18, 0, tzinfo=IST)
    assert outcomes.add_working_days(saturday_evening, 0, [0, 1, 2, 3, 4, 5]).astimezone(IST) == \
        datetime(2026, 12, 7, 11, 0, tzinfo=IST)


def test_outcomes_endpoint_lists_suggested_dates(client_as):
    response = client_as("Sales").get(f"{API}/activities/follow-up-outcomes")
    assert response.status_code == 200
    body = response.json()
    assert len(body["outcomes"]) == 7
    not_interested = next(o for o in body["outcomes"] if o["label"] == "Not interested")
    assert not_interested["requires_next_follow_up"] is False and not_interested["suggested_next_at"] is None
    assert all(o["suggested_next_at"] for o in body["outcomes"] if o["requires_next_follow_up"])


def test_outcomes_endpoint_is_closed_to_store(client_as):
    assert client_as("Store Team").get(f"{API}/activities/follow-up-outcomes").status_code == 403


@pytest.mark.parametrize("value", [
    {"outcomes": []},
    {"outcomes": [{"label": ""}]},
    {"outcomes": [{"label": "A", "next_in_working_days": -1}]},
    {"outcomes": [{"label": "A"}, {"label": "a"}]},
    {"outcomes": [{"label": "A"}], "time_of_day": "25:99"},
    ["not", "an", "object"],
])
def test_admin_cannot_store_invalid_outcomes(client_as, fake_db, value):
    response = client_as("Admin").put(f"{API}/admin/configuration/follow_up_outcomes",
                                      json={"value": value, "reason": "test"})
    assert response.status_code == 422
    assert not any("INSERT INTO sales_configuration" in sql for sql, _ in fake_db.statements)


def test_admin_can_store_valid_outcomes(client_as, fake_db):
    response = client_as("Admin").put(f"{API}/admin/configuration/follow_up_outcomes", json={
        "value": {"outcomes": [{"label": "Called", "next_in_working_days": 2}]}, "reason": "Simpler list"})
    assert response.status_code == 200
    assert any("INSERT INTO sales_configuration" in sql for sql, _ in fake_db.statements)


def _follow_up(**extra):
    return {"activity_id": ACT, "enquiry_id": ENQ, "activity_type": "Follow-up", "title": "Call",
            "status": "Scheduled", "owner_id": SALES_ID, "created_by": SALES_ID,
            "starts_at": datetime(2026, 12, 1, 5, 30, tzinfo=timezone.utc), "ends_at": None,
            "details": {}, **extra}


def test_completion_with_unknown_outcome_is_refused(fake_db, monkeypatch):
    monkeypatch.setattr(activity_service, "_get", lambda db, aid, lock=False: _follow_up())
    with pytest.raises(HTTPException) as exc:
        activity_service.complete_activity(fake_db, ACT, ActivityComplete(outcome="Spoke a bit"), SALES)
    assert exc.value.status_code == 422 and "from the list" in exc.value.detail
    assert fake_db.commits == 0


def test_completion_needs_next_date_when_outcome_has_a_rule(fake_db, monkeypatch):
    monkeypatch.setattr(activity_service, "_get", lambda db, aid, lock=False: _follow_up())
    with pytest.raises(HTTPException) as exc:
        activity_service.complete_activity(fake_db, ACT, ActivityComplete(outcome="Discussed, call back"), SALES)
    assert exc.value.status_code == 422 and "next follow-up date" in exc.value.detail


def test_not_interested_needs_no_next_date(fake_db, monkeypatch):
    monkeypatch.setattr(activity_service, "_get", lambda db, aid, lock=False: _follow_up())
    row = activity_service.complete_activity(fake_db, ACT, ActivityComplete(outcome="not interested"), SALES)
    assert row["status"] == "Completed"
    assert row["details"]["completion_history"][0]["outcome"] == "Not interested"  # canonical label
    assert not any("INSERT INTO sales_activities" in sql for sql, _ in fake_db.statements)
    assert fake_db.commits == 1


def test_meeting_outcome_stays_free_text(fake_db, monkeypatch):
    meeting = _follow_up(activity_type="Meeting")
    monkeypatch.setattr(activity_service, "_get", lambda db, aid, lock=False: meeting)
    row = activity_service.complete_activity(fake_db, ACT, ActivityComplete(outcome="Demo given"), SALES)
    assert row["details"]["completion_history"][0]["outcome"] == "Demo given"


def test_next_follow_up_in_the_past_is_refused(fake_db, monkeypatch):
    monkeypatch.setattr(activity_service, "_get", lambda db, aid, lock=False: _follow_up())
    past = datetime.now(timezone.utc) - timedelta(days=1)
    with pytest.raises(HTTPException) as exc:
        activity_service.complete_activity(
            fake_db, ACT, ActivityComplete(outcome="Other", next_follow_up_at=past), SALES)
    assert exc.value.status_code == 422


# ---------------------------------------------------------------------------
# F5: follow-up scheduling (DD-007)
# ---------------------------------------------------------------------------

def test_completing_a_follow_up_schedules_the_next_one_in_one_transaction(fake_db, monkeypatch):
    monkeypatch.setattr(activity_service, "_get", lambda db, aid, lock=False: _follow_up())
    when = datetime.now(timezone.utc) + timedelta(days=2)
    row = activity_service.complete_activity(
        fake_db, ACT, ActivityComplete(outcome="Discussed, call back", next_follow_up_at=when), SALES)

    inserts = [p for sql, p in fake_db.statements if "INSERT INTO sales_activities" in sql]
    assert len(inserts) == 1
    assert inserts[0]["kind"] == "Follow-up" and inserts[0]["starts"] == when
    assert inserts[0]["owner"] == SALES_ID and inserts[0]["title"] == "Follow-up: Discussed, call back"
    assert '"previous_activity_id": "%s"' % ACT in inserts[0]["details"]
    entry = row["details"]["completion_history"][0]
    assert entry["next_activity_id"]
    refreshes = [p for sql, p in fake_db.statements if "UPDATE sales_enquiries SET next_follow_up_at" in sql]
    assert refreshes and all(p["eid"] == ENQ for p in refreshes)
    assert fake_db.commits == 1


def test_enquiry_next_follow_up_is_the_earliest_scheduled_follow_up(fake_db):
    activity_service.refresh_enquiry_next_follow_up(fake_db, ENQ)
    sql, params = fake_db.statements[0]
    assert "MIN(starts_at)" in sql and "activity_type='Follow-up' AND status='Scheduled'" in sql
    assert params == {"eid": ENQ}


def _sendable(status="Pending Approval", **extra):
    return {"quotation_id": QID, "quotation_number": "QT-1", "enquiry_id": ENQ, "status": status,
            "approval_status": "Approved", "approval_history": [], **extra}


def test_sending_a_quotation_schedules_a_follow_up(fake_db, monkeypatch):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: _sendable())
    monkeypatch.setattr(quotation_service, "sync_enquiry_status", lambda *a, **k: None)
    follow = datetime(2026, 12, 4, 5, 30, tzinfo=timezone.utc)
    quotation_service.confirm_sent(fake_db, QID, SentConfirmation(
        recipient="buyer@example.test", channel="WhatsApp", follow_up_at=follow, notes="With datasheet"), SALES)

    inserts = [p for sql, p in fake_db.statements if "INSERT INTO sales_activities" in sql]
    assert len(inserts) == 1
    assert inserts[0]["kind"] == "Follow-up" and inserts[0]["starts"] == follow
    assert inserts[0]["title"] == "Quotation QT-1 follow-up"
    assert f'"quotation_id": "{QID}"' in inserts[0]["details"]
    update = next(p for sql, p in fake_db.statements if "SET\n                status='Sent'" in sql or "status='Sent'" in sql)
    assert update["follow"] == follow
    assert fake_db.commits == 1


def test_sending_without_a_date_uses_configured_working_days(fake_db, monkeypatch):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: _sendable())
    monkeypatch.setattr(quotation_service, "sync_enquiry_status", lambda *a, **k: None)
    sent = datetime(2026, 12, 4, 6, 0, tzinfo=timezone.utc)  # Friday 11:30 IST
    quotation_service.confirm_sent(fake_db, QID, SentConfirmation(recipient="a@b.test", sent_at=sent), SALES)
    insert = next(p for sql, p in fake_db.statements if "INSERT INTO sales_activities" in sql)
    # 3 working days after Friday, Sunday skipped: Tuesday 11:00 IST
    assert insert["starts"].astimezone(IST) == datetime(2026, 12, 8, 11, 0, tzinfo=IST)


def test_resending_cancels_the_previous_quotation_follow_up(monkeypatch):
    old = _follow_up(details={"quotation_id": QID})
    db = ScriptedDB([("details->>'quotation_id'", Result(rows=[old]))])
    monkeypatch.setattr(quotation_service, "get_quotation", lambda d, qid: _sendable("Under Negotiation"))
    monkeypatch.setattr(quotation_service, "sync_enquiry_status", lambda *a, **k: None)
    quotation_service.confirm_sent(db, QID, SentConfirmation(recipient="a@b.test"), SALES)

    cancelled = [p for sql, p in db.statements if "UPDATE sales_activities SET status" in sql]
    assert cancelled and cancelled[0]["status"] == "Cancelled" and cancelled[0]["id"] == ACT
    assert len(db.sql("INSERT INTO sales_activities")) == 1  # the replacement
    assert db.commits == 1


def test_reminders_skip_enquiries_that_already_have_a_follow_up_activity(fake_db):
    tuesday = datetime(2026, 12, 1, 4, 0, tzinfo=timezone.utc)
    reminder_service.run_due_reminders(fake_db, now=tuesday)
    enquiry_query = next(sql for sql, _ in fake_db.statements if "FROM sales_enquiries" in sql)
    assert "NOT EXISTS" in enquiry_query and "a.status='Scheduled'" in enquiry_query


def test_reminders_use_configured_working_days():
    db = ScriptedDB([("FROM sales_configuration", Result(rows=[{"value": {"working_days": [0]}, "effective_at": None}]))])
    tuesday = datetime(2026, 12, 1, 4, 0, tzinfo=timezone.utc)
    assert reminder_service.run_due_reminders(db, now=tuesday) == {"sent": 0, "skipped_non_working_day": True}


# ---------------------------------------------------------------------------
# F6: approver must differ from submitter (DD-008)
# ---------------------------------------------------------------------------

def _pending(submitter):
    return {"quotation_id": QID, "quotation_number": "QT-1", "enquiry_id": ENQ, "status": "Pending Approval",
            "approval_status": "Pending",
            "approval_history": [{"decision": "Submitted", "actor_id": submitter, "approval_status": "Pending"}]}


def test_submitter_cannot_approve_own_quotation(fake_db, monkeypatch):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: _pending(MANAGER_ID))
    with pytest.raises(HTTPException) as exc:
        quotation_service.decide_approval(fake_db, QID, ApprovalDecision(decision="Approved"), MANAGER)
    assert exc.value.status_code == 403
    assert "another Sales Manager or Admin" in exc.value.detail
    assert fake_db.statements == [] and fake_db.commits == 0


def test_submitter_cannot_reject_own_quotation_either(fake_db, monkeypatch):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: _pending(MANAGER_ID))
    with pytest.raises(HTTPException) as exc:
        quotation_service.decide_approval(
            fake_db, QID, ApprovalDecision(decision="Rejected", comments="no"), MANAGER)
    assert exc.value.status_code == 403


def test_a_different_approver_can_approve(fake_db, monkeypatch):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: _pending(SALES_ID))
    quotation_service.decide_approval(fake_db, QID, ApprovalDecision(decision="Approved"), MANAGER)
    update = next(p for sql, p in fake_db.statements if "SET approval_status=:approval" in sql)
    assert update["approval"] == "Approved"
    assert fake_db.commits == 1


def test_latest_submission_counts_after_a_rejection(fake_db, monkeypatch):
    q = _pending(SALES_ID)
    q["approval_history"] += [{"decision": "Rejected", "actor_id": MANAGER_ID},
                              {"decision": "Submitted", "actor_id": MANAGER_ID}]
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: q)
    with pytest.raises(HTTPException) as exc:
        quotation_service.decide_approval(fake_db, QID, ApprovalDecision(decision="Approved"), MANAGER)
    assert exc.value.status_code == 403


def test_submission_notifies_other_approvers_only(fake_db, monkeypatch):
    draft = {"quotation_id": QID, "quotation_number": "QT-1", "enquiry_id": ENQ, "status": "Draft",
             "approval_status": "Not Submitted", "approval_history": [], "total_amount": 100}
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: draft)
    quotation_service.change_status(fake_db, QID, StatusChange(status="Pending Approval"), MANAGER)
    sql, params = next((s, p) for s, p in fake_db.statements if "role IN ('Sales Manager','Admin')" in s)
    assert "user_id<>:submitter" in sql and params == {"submitter": MANAGER_ID}


# ---------------------------------------------------------------------------
# F7: approved-but-unsent quotations
# ---------------------------------------------------------------------------

def test_workload_counts_pending_and_approved_quotations_separately(fake_db):
    report_service.workload(fake_db, MANAGER)
    sql = fake_db.statements[0][0]
    assert "q.approval_status='Pending') AS pending_quotations" in sql
    assert "AS approved_not_sent" in sql


# ---------------------------------------------------------------------------
# F8: customer outcomes (DD-009)
# ---------------------------------------------------------------------------

@pytest.fixture
def response_env(monkeypatch):
    """A Sent quotation with recorded side effects."""
    calls = {"sync": [], "lost": [], "revision": []}
    state = {"quote": _sendable("Sent")}
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: state["quote"])
    monkeypatch.setattr(quotation_service, "sync_enquiry_status",
                        lambda db, eid, event, actor, reason=None: calls["sync"].append(event))

    def fake_lost(db, enquiry_id, reason, details, remarks, user, *, commit=True):
        calls["lost"].append({"enquiry_id": enquiry_id, "reason": reason, "details": details, "commit": commit})
        return {}, None

    def fake_revision(db, qid, user, revision_reason=None, *, commit=True, allow_won=False, superseded_note=None):
        calls["revision"].append({"reason": revision_reason, "commit": commit, "note": superseded_note})
        return {"quotation_id": R1, "quotation_number": "QT-1-R1"}

    monkeypatch.setattr(quotation_service, "mark_enquiry_lost", fake_lost)
    monkeypatch.setattr(quotation_service, "create_revision", fake_revision)
    return calls, state


def _statuses(db):
    return [p["s"] for sql, p in db.statements if "UPDATE quotations SET status=:s" in sql]


def test_customer_won(fake_db, response_env):
    calls, _ = response_env
    result = quotation_service.customer_response(fake_db, QID, CustomerResponse(outcome="Won", notes="PO coming"), SALES)
    assert _statuses(fake_db) == ["Won"]
    assert calls["sync"] == ["quotation_won"]
    history = next(p for sql, p in fake_db.statements if "INSERT INTO quotation_status_history" in sql)
    assert history["notes"] == "Customer accepted. PO coming"
    assert result["outcome"] == "Won" and fake_db.commits == 1


def test_customer_negotiation_schedules_a_follow_up(fake_db, response_env):
    calls, _ = response_env
    result = quotation_service.customer_response(fake_db, QID, CustomerResponse(outcome="Negotiation"), SALES)
    assert _statuses(fake_db) == ["Under Negotiation"]
    assert calls["sync"] == []  # enquiry status unchanged
    insert = next(p for sql, p in fake_db.statements if "INSERT INTO sales_activities" in sql)
    assert insert["title"] == "Negotiation follow-up: QT-1"
    assert result["follow_up_activity_id"]


def test_negotiation_only_from_sent(fake_db, response_env):
    _, state = response_env
    state["quote"] = _sendable("Under Negotiation")
    with pytest.raises(HTTPException) as exc:
        quotation_service.customer_response(fake_db, QID, CustomerResponse(outcome="Negotiation"), SALES)
    assert exc.value.status_code == 409


@pytest.mark.parametrize("status", ["Draft", "Pending Approval", "Won", "Lost", "Superseded"])
def test_customer_response_needs_a_sent_quotation(fake_db, response_env, status):
    _, state = response_env
    state["quote"] = _sendable(status)
    with pytest.raises(HTTPException) as exc:
        quotation_service.customer_response(fake_db, QID, CustomerResponse(outcome="Won"), SALES)
    assert exc.value.status_code == 409
    assert fake_db.commits == 0


def test_revision_requested_creates_a_draft_revision_and_a_task(fake_db, response_env):
    calls, _ = response_env
    result = quotation_service.customer_response(fake_db, QID, CustomerResponse(
        outcome="Revision Requested", revision_details="Add 5 spare batteries"), SALES)
    assert calls["revision"] == [{"reason": "Customer requested: Add 5 spare batteries", "commit": False,
                                  "note": "Customer requested a revision: Add 5 spare batteries"}]
    insert = next(p for sql, p in fake_db.statements if "INSERT INTO sales_activities" in sql)
    assert insert["title"] == "Prepare revision QT-1-R1"
    assert f'"quotation_id": "{R1}"' in insert["details"]
    assert result["revision"]["quotation_id"] == R1
    assert fake_db.commits == 1


def test_lost_with_no_other_open_quotation_marks_the_enquiry_lost(response_env):
    calls, _ = response_env
    db = ScriptedDB([("SELECT quotation_number FROM quotations", Result(scalars=[]))])
    result = quotation_service.customer_response(db, QID, CustomerResponse(
        outcome="Lost", lost_reason="Price Too High", lost_reason_details="Competitor 10% cheaper"), SALES)
    assert _statuses(db) == ["Lost"]
    assert calls["lost"] == [{"enquiry_id": ENQ, "reason": "Price Too High",
                              "details": "Competitor 10% cheaper", "commit": False}]
    assert result["enquiry_marked_lost"] is True
    assert db.commits == 1


def test_lost_with_another_open_quotation_keeps_the_enquiry_open(response_env):
    calls, _ = response_env
    db = ScriptedDB([("SELECT quotation_number FROM quotations", Result(scalars=["QT-2"]))])
    result = quotation_service.customer_response(db, QID, CustomerResponse(
        outcome="Lost", lost_reason="Other", lost_reason_details="Option A dropped"), SALES)
    assert _statuses(db) == ["Lost"]
    assert calls["lost"] == []
    assert result["enquiry_marked_lost"] is False
    note = next(p for sql, p in db.statements if "INSERT INTO quotation_status_history" in sql)["notes"]
    assert "Enquiry kept open: QT-2 still open" in note


def test_other_open_quotation_query_ignores_closed_and_superseded(response_env):
    db = ScriptedDB()
    quotation_service._other_open_quotations(db, _sendable("Sent"))
    sql, params = db.statements[0]
    assert "status IN ('Draft','Pending Approval','Sent','Under Negotiation')" in sql
    assert params == {"eid": ENQ, "qid": QID}


@pytest.mark.parametrize("body", [
    {"outcome": "Lost"},
    {"outcome": "Lost", "lost_reason": "Price Too High"},
    {"outcome": "Lost", "lost_reason": "Too pricey", "lost_reason_details": "x"},
    {"outcome": "Revision Requested"},
    {"outcome": "Maybe"},
])
def test_customer_response_validation(client_as, body):
    assert client_as("Sales").post(f"{API}/quotations/{QID}/customer-response", json=body).status_code == 422


def test_customer_response_endpoint_checks_access(client_as, monkeypatch):
    checked, recorded = [], []
    monkeypatch.setattr(quotation_endpoints, "_assert_quote_access", lambda db, qid, user: checked.append(qid))
    monkeypatch.setattr(quotation_endpoints.service, "customer_response",
                        lambda db, qid, payload, user: recorded.append(payload.outcome) or {"outcome": payload.outcome})
    response = client_as("Sales").post(f"{API}/quotations/{QID}/customer-response", json={"outcome": "Won"})
    assert response.status_code == 200
    assert checked == [QID] and recorded == ["Won"]
    assert client_as("Store Team").post(f"{API}/quotations/{QID}/customer-response",
                                        json={"outcome": "Won"}).status_code == 403


# ---------------------------------------------------------------------------
# F9: send notes in history
# ---------------------------------------------------------------------------

def test_send_notes_appear_in_quotation_history(fake_db, monkeypatch):
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: _sendable())
    monkeypatch.setattr(quotation_service, "sync_enquiry_status", lambda *a, **k: None)
    quotation_service.confirm_sent(fake_db, QID, SentConfirmation(
        recipient="buyer@example.test", channel="Email", notes="Sent with datasheet\nCall Monday"), SALES)
    history = next(p for sql, p in fake_db.statements if "INSERT INTO quotation_status_history" in sql)
    assert history["notes"] == "Sent via Email to buyer@example.test — Sent with datasheet\nCall Monday"


def test_send_note_without_notes():
    assert quotation_service._sent_note(SentConfirmation(recipient="x@y.test", channel="Hand Delivery")) == \
        "Sent via Hand Delivery to x@y.test"


# ---------------------------------------------------------------------------
# F11: SOR delivery fields
# ---------------------------------------------------------------------------

def _sor(**extra):
    data = {"enquiry_id": ENQ, "purchase_document_id": PO, "quotation_id": QID,
            "items": [{"description": "Radio", "quantity": 2, "rate": 100}],
            "delivery_date": date.today() + timedelta(days=10), "delivery_address": "  Plot 4, MIDC, Pune  "}
    data.update(extra)
    return SorCreate(**{k: v for k, v in data.items() if v is not None})


@pytest.mark.parametrize("missing", ["delivery_date", "delivery_address"])
def test_sor_needs_delivery_date_and_address(missing):
    with pytest.raises(ValidationError):
        _sor(**{missing: None})


def test_sor_delivery_date_cannot_be_in_the_past():
    with pytest.raises(ValidationError, match="Delivery date cannot be in the past"):
        _sor(delivery_date=date.today() - timedelta(days=2))


def test_sor_blank_address_is_refused():
    with pytest.raises(ValidationError, match="Enter the delivery address"):
        _sor(delivery_address="   ")


def test_sor_create_endpoint_rejects_missing_delivery_fields(client_as):
    response = client_as("Sales").post(f"{API}/orders/sor", json={
        "enquiry_id": ENQ, "purchase_document_id": PO, "quotation_id": QID,
        "items": [{"description": "Radio", "quantity": 1, "rate": 1}]})
    assert response.status_code == 422


def _sor_db():
    return ScriptedDB([
        ("nextval('sales_sor_number_seq')", Result(scalar="SOR-2026-000009")),
        ("FROM quotations WHERE quotation_id", Result(rows=[{
            "quotation_number": "QT-1", "subtotal": 145000, "freight": 1000, "taxable_amount": 146000,
            "tax_percent": 18, "tax_amount": 26280, "security_deposit": 0, "total_amount": 172280}])),
    ])


def _patch_sor_checks(monkeypatch):
    doc = {"record_id": PO, "record_type": "purchase_document", "status": "Registered",
           "payload": {"enquiry_id": ENQ, "quotation_id": QID, "amount": "172280.00"}}
    monkeypatch.setattr(order_service, "_assert_enquiry_access", lambda *a: None)
    monkeypatch.setattr(order_service, "_assert_sor_quotation", lambda *a: None)
    monkeypatch.setattr(order_service, "_row", lambda db, rid, kind=None, lock=False: doc)
    monkeypatch.setattr(order_service, "sync_enquiry_status", lambda *a, **k: None)


def test_sor_stores_delivery_fields_and_quotation_totals(monkeypatch):
    _patch_sor_checks(monkeypatch)
    db = _sor_db()
    row = order_service.create_sor(db, _sor(payment_terms="  100% against delivery "), SALES)
    payload = row["payload"]
    assert payload["delivery_date"] == (date.today() + timedelta(days=10)).isoformat()
    assert payload["delivery_address"] == "Plot 4, MIDC, Pune"
    assert payload["payment_terms"] == "100% against delivery"
    assert payload["quotation_totals"]["subtotal"] == "145000.00"
    assert payload["quotation_totals"]["total_amount"] == "172280.00"
    assert payload["purchase_document_amount"] == "172280.00"


# ---------------------------------------------------------------------------
# F12: PO/WO amount check
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("quoted,ordered,status,difference", [
    ("172280.00", "172280", "matched", "0.00"),
    ("172280.00", "145000", "mismatch", "-27280.00"),
    ("172280.00", None, "not_provided", None),
    (None, "100", "no_quotation", None),
])
def test_amount_check(quoted, ordered, status, difference):
    check = order_service.amount_check(quoted, ordered)
    assert check["status"] == status
    assert check["difference"] == difference
    assert bool(check["warning"]) == (status in ("mismatch", "no_quotation"))


def test_purchase_document_records_amount_check_without_blocking(monkeypatch):
    monkeypatch.setattr(order_service, "_assert_enquiry_access", lambda *a: None)
    monkeypatch.setattr(order_service, "sync_enquiry_status", lambda *a, **k: None)
    db = _sor_db()
    row = order_service.register_purchase_document(db, PurchaseDocumentCreate(
        enquiry_id=ENQ, quotation_id=QID, document_type="PO", document_number="PO-1", amount="145000"), SALES)
    assert row["payload"]["amount_check"]["status"] == "mismatch"
    assert row["status"] == "Registered" and db.commits == 1


# ---------------------------------------------------------------------------
# Batch 2b (Greenfield Hospital click test): F18, F19, F21
# ---------------------------------------------------------------------------

def _draft(**extra):
    return {"quotation_id": QID, "quotation_number": "QT-1", "enquiry_id": ENQ, "status": "Draft",
            "approval_status": "Not Submitted", "approval_history": [], "is_latest_revision": True,
            "items": [], "freight": 0, "tax_percent": 18, "security_deposit": 0, **extra}


def test_superseded_draft_revision_cannot_be_edited(fake_db, monkeypatch):
    from app.modules.quotations.schemas import QuotationDraftUpdate
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: _draft(is_latest_revision=False))
    with pytest.raises(HTTPException) as exc:
        quotation_service.update_draft(fake_db, QID, QuotationDraftUpdate(subject="x"), SALES)
    assert exc.value.status_code == 409 and exc.value.detail == "Only the latest revision can be edited"
    assert fake_db.statements == [] and fake_db.commits == 0


def test_latest_draft_revision_can_be_edited(fake_db, monkeypatch):
    from app.modules.quotations.schemas import QuotationDraftUpdate
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: _draft())
    monkeypatch.setattr(quotation_service, "_fetch", lambda db, qid: _draft())
    quotation_service.update_draft(fake_db, QID, QuotationDraftUpdate(subject="25 radios", freight=500), SALES)
    update = next(p for sql, p in fake_db.statements if sql.startswith("UPDATE quotations SET subject"))
    assert update["v_subject"] == "25 radios"
    assert fake_db.commits == 1


def test_sent_quotation_still_cannot_be_edited(fake_db, monkeypatch):
    from app.modules.quotations.schemas import QuotationDraftUpdate
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: _draft(status="Sent"))
    with pytest.raises(HTTPException) as exc:
        quotation_service.update_draft(fake_db, QID, QuotationDraftUpdate(subject="x"), SALES)
    assert exc.value.detail == "Only Draft quotations can be edited"


def test_quotation_shows_its_next_scheduled_follow_up():
    when = datetime(2026, 12, 8, 5, 30, tzinfo=timezone.utc)
    db = ScriptedDB([("SELECT MIN(starts_at) FROM sales_activities", Result(scalar=when))])
    shown = quotation_service.present_quotation(db, {"quotation_id": QID, "approval_history": []})
    assert shown["next_follow_up_at"] == when
    sql, params = db.sql("SELECT MIN(starts_at)")[0]
    assert "activity_type='Follow-up'" in sql and "status='Scheduled'" in sql
    assert "details->>'quotation_id'=:qid" in sql and params == {"qid": QID}


def test_quotation_without_scheduled_follow_up_shows_none(fake_db):
    assert quotation_service.present_quotation(fake_db, {"quotation_id": QID})["next_follow_up_at"] is None


def _approved_sor():
    return {"record_id": "s1", "record_type": "sor", "status": "Approved", "created_by": SALES_ID,
            "payload": {"enquiry_id": ENQ, "sor_number": "SOR-2026-000001",
                        "items": [{"item_id": "i1", "quantity": "10"}],
                        "review_history": [{"actor_id": MANAGER_ID}], "deliveries": []}}


def test_sor_action_responses_carry_names(monkeypatch):
    from app.modules.sales_orders.schemas import DeliveryCreate, SorReview
    monkeypatch.setattr(order_service, "_notify_sales_team", lambda *a, **k: None)
    monkeypatch.setattr(order_service, "sync_enquiry_status", lambda *a, **k: None)

    db = ScriptedDB([USERS])
    pending = {**_approved_sor(), "status": "Pending Review",
               "payload": {**_approved_sor()["payload"], "review_history": []}}
    monkeypatch.setattr(order_service, "_row", lambda d, rid, kind=None, lock=False: pending)
    reviewed = order_service.review_sor(db, "s1", SorReview(decision="Approved"), MANAGER)
    assert reviewed["created_by_name"] == "Asha Sales"
    assert reviewed["payload"]["review_history"][0]["actor_name"] == "Mohan Manager"

    monkeypatch.setattr(order_service, "_row", lambda d, rid, kind=None, lock=False: _approved_sor())
    delivered = order_service.create_delivery(db, "s1", DeliveryCreate(delivered_at=date.today(),
                                                                       quantities={"i1": 4}), MANAGER)
    assert delivered["created_by_name"] == "Asha Sales"
    assert delivered["payload"]["deliveries"][0]["actor_name"] == "Mohan Manager"


def test_names_are_added_after_commit_only(monkeypatch):
    """The stored payload (written before the commit) has no names."""
    from app.modules.sales_orders.schemas import SorReview
    monkeypatch.setattr(order_service, "_notify_sales_team", lambda *a, **k: None)
    monkeypatch.setattr(order_service, "sync_enquiry_status", lambda *a, **k: None)
    pending = {**_approved_sor(), "status": "Pending Review",
               "payload": {**_approved_sor()["payload"], "review_history": []}}
    monkeypatch.setattr(order_service, "_row", lambda d, rid, kind=None, lock=False: pending)
    db = ScriptedDB([USERS])
    order_service.review_sor(db, "s1", SorReview(decision="Approved"), MANAGER)
    stored = next(p for sql, p in db.statements if "UPDATE sales_order_records" in sql)["payload"]
    assert "actor_name" not in stored and "created_by_name" not in stored


def test_editing_items_replaces_them_with_all_fields(fake_db, monkeypatch):
    """F19 uses PATCH with items. Items must keep their defaults and must not be refused as unsupported."""
    from app.modules.quotations.schemas import QuotationDraftUpdate
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: _draft())
    monkeypatch.setattr(quotation_service, "_fetch", lambda db, qid: _draft())
    quotation_service.update_draft(fake_db, QID, QuotationDraftUpdate(
        items=[{"description": "Radio", "quantity": 25, "rate": 7250}]), SALES)
    assert any("DELETE FROM quotation_items" in sql for sql, _ in fake_db.statements)
    insert = next(p for sql, p in fake_db.statements if "INSERT INTO quotation_items" in sql)
    assert insert["product_code"] is None and fake_db.commits == 1


# ---------------------------------------------------------------------------
# F19 follow-up: the Edit quotation page sends the full QuotationDraftUpdate body
# ---------------------------------------------------------------------------

# Exactly what QuotationEditPage.save() sends (numbers from itemsPayload are strings).
# Reproduces QT-202612-E87423: qty 5 -> 10 and one of two items removed.
EDIT_PAGE_BODY = {
    "subject": "Supply of 10 radios",
    "validity_days": 45,
    "tax_percent": 18,
    "tax_type": "GST",
    "freight": 500,
    "security_deposit": 0,
    "terms": ["Delivery within 2 weeks", "Payment 100% advance"],
    "scope_clauses": ["Installation at site"],
    "items": [{"description": "Radio", "product_code": None, "quantity": "10", "unit": "Nos",
               "rate": "7250", "duration": "1", "position": 1}],
}


def _patch_draft(fake_db, monkeypatch, body):
    from app.modules.quotations.schemas import QuotationDraftUpdate
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: _draft())
    monkeypatch.setattr(quotation_service, "_fetch", lambda db, qid: _draft())
    return quotation_service.update_draft(fake_db, QID, QuotationDraftUpdate(**body), SALES)


def _column_update(fake_db):
    return next((sql, p) for sql, p in fake_db.statements if sql.startswith("UPDATE quotations SET")
                and "subtotal=" not in sql)


def test_edit_page_full_payload_is_accepted(fake_db, monkeypatch):
    _patch_draft(fake_db, monkeypatch, EDIT_PAGE_BODY)
    sql, params = _column_update(fake_db)
    for column in ("subject", "validity_days", "tax_percent", "tax_type", "freight", "security_deposit"):
        assert f"{column}=:v_{column}" in sql
    assert "terms_json=CAST(:v_terms_json AS jsonb)" in sql
    assert "scope_json=CAST(:v_scope_json AS jsonb)" in sql
    assert params["v_terms_json"] == '["Delivery within 2 weeks", "Payment 100% advance"]'
    # DD-013: plain-string clauses are stored as {text} objects.
    assert params["v_scope_json"] == '[{"text": "Installation at site"}]'
    assert any("DELETE FROM quotation_items" in s for s, _ in fake_db.statements)
    inserts = [p for s, p in fake_db.statements if "INSERT INTO quotation_items" in s]
    assert len(inserts) == 1 and str(inserts[0]["quantity"]) == "10"
    assert fake_db.commits == 1


def test_edit_page_full_payload_through_endpoint(client_as, fake_db, monkeypatch):
    monkeypatch.setattr(quotation_endpoints, "_assert_quote_access", lambda *a: None)
    monkeypatch.setattr(quotation_service, "get_quotation", lambda db, qid: _draft())
    monkeypatch.setattr(quotation_service, "_fetch", lambda db, qid: _draft())
    monkeypatch.setattr(quotation_service, "present_quotation", lambda db, q: {"quotation_id": q["quotation_id"]})
    response = client_as("Sales").patch(f"{API}/quotations/{QID}", json=EDIT_PAGE_BODY)
    assert response.status_code == 200, response.text
    assert fake_db.commits == 1


def test_schema_and_service_fields_match():
    from app.modules.quotations.schemas import QuotationDraftUpdate
    assert set(QuotationDraftUpdate.model_fields) == set(quotation_service._DRAFT_COLUMNS) | {"items", "parts"}


def test_validity_change_recalculates_valid_until(fake_db, monkeypatch):
    _patch_draft(fake_db, monkeypatch, {"validity_days": 45})
    sql, params = _column_update(fake_db)
    assert "valid_until=CAST(quotation_date + (:v_validity_days * INTERVAL '1 day') AS date)" in sql
    assert params["v_validity_days"] == 45


def test_valid_until_unchanged_without_validity(fake_db, monkeypatch):
    _patch_draft(fake_db, monkeypatch, {"subject": "x"})
    sql, _ = _column_update(fake_db)
    assert "valid_until" not in sql


def test_unsupported_field_is_named(fake_db, monkeypatch):
    columns = {k: v for k, v in quotation_service._DRAFT_COLUMNS.items() if k != "freight"}
    monkeypatch.setattr(quotation_service, "_DRAFT_COLUMNS", columns)
    with pytest.raises(HTTPException) as exc:
        _patch_draft(fake_db, monkeypatch, {"freight": 100, "items": [{"description": "R", "quantity": 1, "rate": 1}]})
    assert exc.value.status_code == 422 and exc.value.detail == "Unsupported field: freight"
    assert fake_db.statements == [] and fake_db.commits == 0
