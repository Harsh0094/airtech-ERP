"""Enquiry numbers: ENQ-MMYYYY-NN (DD-016 rule 3).

The sequence restarts each month (Asia/Kolkata) and has at least two digits.
The next value comes from enquiry_number_counters, incremented by an upsert in the
caller's transaction. The row lock serializes concurrent creators until commit, and
a rolled-back create rolls the counter back too, so numbers have no gaps.
Numbers issued before DD-016 (ENQ-YYYYMM-HEX) are never changed.
"""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import text

BUSINESS_TZ = ZoneInfo("Asia/Kolkata")

NEXT_VALUE_SQL = text("""
    INSERT INTO enquiry_number_counters (period, last_value) VALUES (:period, 1)
    ON CONFLICT (period) DO UPDATE SET last_value = enquiry_number_counters.last_value + 1
    RETURNING last_value
""")


def enquiry_period(now: datetime | None = None) -> str:
    """MMYYYY of the business month, e.g. '122026'."""
    return (now or datetime.now(timezone.utc)).astimezone(BUSINESS_TZ).strftime("%m%Y")


def format_enquiry_number(period: str, value: int) -> str:
    return f"ENQ-{period}-{value:02d}"


def generate_enquiry_number(db, now: datetime | None = None) -> str:
    period = enquiry_period(now)
    value = db.execute(NEXT_VALUE_SQL, {"period": period}).scalar_one()
    return format_enquiry_number(period, int(value))
