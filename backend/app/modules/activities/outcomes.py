"""Follow-up outcomes and the suggested next follow-up date (DD-006).

The outcome list is Admin-configurable through `/admin/configuration/follow_up_outcomes`.
Working days come from `follow_up_reminders.working_days` (Monday=0 ... Sunday=6, default Monday-Saturday).
"""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from app.modules.configuration.service import get_config_value

OUTCOMES_KEY = "follow_up_outcomes"
REMINDERS_KEY = "follow_up_reminders"
QUOTATION_FOLLOW_UP_KEY = "quotation_follow_up_days"
DEFAULT_WORKING_DAYS = [0, 1, 2, 3, 4, 5]
DEFAULT_QUOTATION_FOLLOW_UP_DAYS = 3
DEFAULT_NEGOTIATION_FOLLOW_UP_DAYS = 2

DEFAULT_FOLLOW_UP_OUTCOMES = {
    "outcomes": [
        {"label": "Interested – quotation requested", "next_in_working_days": 1},
        {"label": "Discussed, call back", "next_in_working_days": 2},
        {"label": "Not reachable", "next_in_working_days": 1},
        {"label": "Quotation under review", "next_in_working_days": 3},
        {"label": "Negotiation in progress", "next_in_working_days": 2},
        {"label": "Not interested", "next_in_working_days": None},
        {"label": "Other", "next_in_working_days": 2},
    ],
    "time_of_day": "11:00",
    "timezone": "Asia/Kolkata",
    "allow_custom": False,
}


def validate_outcomes_config(value):
    """Return a list of problems with a `follow_up_outcomes` value (empty when valid)."""
    if not isinstance(value, dict):
        return ["Value must be an object with an 'outcomes' list"]
    problems = []
    outcomes = value.get("outcomes")
    if not isinstance(outcomes, list) or not outcomes:
        problems.append("'outcomes' must be a non-empty list")
    else:
        labels = set()
        for index, item in enumerate(outcomes, start=1):
            if not isinstance(item, dict):
                problems.append(f"Outcome {index} must be an object")
                continue
            label = item.get("label")
            if not isinstance(label, str) or not label.strip() or len(label) > 160:
                problems.append(f"Outcome {index} needs a label of 1 to 160 characters")
            elif label.strip().lower() in labels:
                problems.append(f"Outcome '{label}' is listed twice")
            else:
                labels.add(label.strip().lower())
            days = item.get("next_in_working_days")
            if days is not None and (not isinstance(days, int) or isinstance(days, bool) or days < 0 or days > 60):
                problems.append(f"Outcome {index}: next_in_working_days must be empty or a whole number from 0 to 60")
    time_of_day = value.get("time_of_day", "11:00")
    try:
        _parse_time(time_of_day)
    except (TypeError, ValueError):
        problems.append("'time_of_day' must be HH:MM")
    try:
        ZoneInfo(value.get("timezone", "Asia/Kolkata"))
    except Exception:
        problems.append("'timezone' must be an IANA timezone such as Asia/Kolkata")
    if "allow_custom" in value and not isinstance(value["allow_custom"], bool):
        problems.append("'allow_custom' must be true or false")
    return problems


def _parse_time(value):
    hours, minutes = str(value).split(":")
    return time(int(hours), int(minutes))


def get_outcomes_config(db):
    value = get_config_value(db, OUTCOMES_KEY, None)
    if value is None or validate_outcomes_config(value):
        return DEFAULT_FOLLOW_UP_OUTCOMES
    return {**DEFAULT_FOLLOW_UP_OUTCOMES, **value}


def get_working_days(db):
    config = get_config_value(db, REMINDERS_KEY, {})
    days = config.get("working_days", DEFAULT_WORKING_DAYS) if isinstance(config, dict) else DEFAULT_WORKING_DAYS
    if (not isinstance(days, list) or not days
            or any(not isinstance(day, int) or isinstance(day, bool) or day < 0 or day > 6 for day in days)):
        return DEFAULT_WORKING_DAYS
    return days


def find_outcome(config, label):
    wanted = (label or "").strip().lower()
    return next((item for item in config["outcomes"] if item["label"].strip().lower() == wanted), None)


def add_working_days(from_dt, days, working_days, time_of_day="11:00", tz_name="Asia/Kolkata"):
    """Move `days` working days forward from `from_dt` (local date) and return that day at `time_of_day`, in UTC.

    With days=0 the result is today at `time_of_day` if that is a working day still ahead, else the next working day.
    """
    zone = ZoneInfo(tz_name)
    local = (from_dt or datetime.now(timezone.utc)).astimezone(zone)
    at = _parse_time(time_of_day)
    day = local.date()
    if days == 0:
        candidate = datetime.combine(day, at, zone)
        if day.weekday() in working_days and candidate > local:
            return candidate.astimezone(timezone.utc)
        days = 1
    remaining = days
    while remaining > 0:
        day += timedelta(days=1)
        if day.weekday() in working_days:
            remaining -= 1
    return datetime.combine(day, at, zone).astimezone(timezone.utc)


def suggest_in_working_days(db, days, from_dt=None):
    config = get_outcomes_config(db)
    return add_working_days(from_dt, days, get_working_days(db), config["time_of_day"], config["timezone"])


def list_outcomes(db, now=None):
    config = get_outcomes_config(db)
    working_days = get_working_days(db)
    result = []
    for item in config["outcomes"]:
        days = item.get("next_in_working_days")
        result.append({
            "label": item["label"],
            "next_in_working_days": days,
            "requires_next_follow_up": days is not None,
            "suggested_next_at": (add_working_days(now, days, working_days, config["time_of_day"], config["timezone"])
                                  if days is not None else None),
        })
    return {"outcomes": result, "allow_custom": config["allow_custom"],
            "time_of_day": config["time_of_day"], "timezone": config["timezone"], "working_days": working_days}


def quotation_follow_up_days(db):
    days = get_config_value(db, QUOTATION_FOLLOW_UP_KEY, DEFAULT_QUOTATION_FOLLOW_UP_DAYS)
    if isinstance(days, dict):
        days = days.get("days", DEFAULT_QUOTATION_FOLLOW_UP_DAYS)
    if not isinstance(days, int) or isinstance(days, bool) or days < 0 or days > 60:
        return DEFAULT_QUOTATION_FOLLOW_UP_DAYS
    return days
