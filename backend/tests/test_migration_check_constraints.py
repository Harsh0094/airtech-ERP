"""The CHECK constraints in migration 013 must list exactly the values the code accepts."""
import re
from pathlib import Path
from typing import get_args

import pytest

from app.modules.auth.schemas import UserRole
from app.modules.enquiries.schemas import EnquiryCategory, EnquiryType

MIGRATION = Path(__file__).resolve().parents[1] / "migrations" / "013_align_check_constraints.sql"


def _check_values(constraint, column):
    # The latest migration that (re)defines the constraint is the one in force.
    for path in sorted(MIGRATION.parent.glob("*.sql"), reverse=True):
        sql = path.read_text(encoding="utf-8")
        match = re.search(rf"ADD CONSTRAINT {constraint} CHECK \({column} IN \((.*?)\)\)", sql, re.S)
        if match:
            return set(re.findall(r"'([^']*)'", match.group(1)))
    raise AssertionError(f"{constraint} definition not found in any migration")


@pytest.mark.parametrize("constraint,column,literal", [
    ("ck_users_role", "role", UserRole),
    ("ck_sales_enquiries_type", "enquiry_type", EnquiryType),
    ("ck_sales_enquiries_category", "enquiry_category", EnquiryCategory),
])
def test_check_constraint_matches_code_literal(constraint, column, literal):
    assert _check_values(constraint, column) == set(get_args(literal))


def test_migration_is_safe_on_old_and_fresh_databases():
    sql = MIGRATION.read_text(encoding="utf-8")
    for name in ("ck_users_role", "ck_sales_enquiries_type", "ck_sales_enquiries_category"):
        assert f"DROP CONSTRAINT IF EXISTS {name};" in sql
    assert sql.count(") NOT VALID;") == 3
    # scripts/migrate.py splits on ';' everywhere: no DO blocks, and no ';' in comments.
    assert "$$" not in sql
    comments = [line for line in sql.splitlines() if line.lstrip().startswith("--")]
    assert not any(";" in line for line in comments)


def test_enquiry_create_rejects_unknown_type():
    from pydantic import ValidationError
    from app.modules.enquiries.schemas import EnquiryCreate

    base = {"customer_name": "C", "phone": "9820000000", "email": "c@example.com",
            "enquiry_category": "Rental", "requirement": "r"}
    EnquiryCreate(**base, enquiry_type="New Client")
    with pytest.raises(ValidationError):
        EnquiryCreate(**base, enquiry_type="New")


# Migration 015: enquiry status ---------------------------------------------------

STATUS_MIGRATION = MIGRATION.parent / "015_enquiry_status_check.sql"


def test_status_check_matches_enquiry_status_literal():
    from app.modules.enquiries.schemas import EnquiryStatus

    sql = STATUS_MIGRATION.read_text(encoding="utf-8")
    match = re.search(r"ADD CONSTRAINT ck_sales_enquiries_status CHECK \(status IN \((.*?)\)\)", sql, re.S)
    assert match, "ck_sales_enquiries_status definition not found in 015 migration"
    assert set(re.findall(r"'([^']*)'", match.group(1))) == set(get_args(EnquiryStatus))
    assert "Order Rejected – Sales Follow-up" in match.group(1)  # en dash, byte-exact


def test_status_migration_is_idempotent_and_safe():
    raw = STATUS_MIGRATION.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), "no BOM: the first statement would not parse"
    sql = raw.decode("utf-8")
    assert "DROP CONSTRAINT IF EXISTS ck_sales_enquiries_status;" in sql
    assert sql.count(") NOT VALID;") == 1
    assert "$$" not in sql
    comments = [line for line in sql.splitlines() if line.lstrip().startswith("--")]
    assert not any(";" in line for line in comments)
