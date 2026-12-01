"""The CHECK constraints in migration 013 must list exactly the values the code accepts."""
import re
from pathlib import Path
from typing import get_args

import pytest

from app.modules.auth.schemas import UserRole
from app.modules.enquiries.schemas import EnquiryCategory, EnquiryType

MIGRATION = Path(__file__).resolve().parents[1] / "migrations" / "013_align_check_constraints.sql"


def _check_values(constraint, column):
    sql = MIGRATION.read_text(encoding="utf-8")
    match = re.search(rf"ADD CONSTRAINT {constraint} CHECK \({column} IN \((.*?)\)\)", sql, re.S)
    assert match, f"{constraint} definition not found in 013 migration"
    return set(re.findall(r"'([^']*)'", match.group(1)))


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

    base = {"customer_name": "C", "phone": "1", "enquiry_category": "Rental", "requirement": "r"}
    EnquiryCreate(**base, enquiry_type="New Client")
    with pytest.raises(ValidationError):
        EnquiryCreate(**base, enquiry_type="New")
