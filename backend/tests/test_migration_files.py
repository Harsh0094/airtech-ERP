"""Static checks on migrations/*.sql that protect scripts/migrate.py's naive ';' split."""
import re
from pathlib import Path

import pytest

MIGRATIONS = sorted((Path(__file__).resolve().parents[1] / "migrations").glob("*.sql"))
LEGACY_014 = Path(__file__).resolve().parents[1] / "migrations" / "014_align_legacy_columns.sql"


@pytest.mark.parametrize("path", MIGRATIONS, ids=lambda p: p.name)
def test_no_semicolons_in_comments(path):
    # migrate.py splits on every ';', including inside comments, which breaks the statement.
    bad = [line for line in path.read_text(encoding="utf-8").splitlines()
           if "--" in line and ";" in line.split("--", 1)[1]]
    assert not bad, bad


def test_014_only_adds_and_relaxes():
    sql = LEGACY_014.read_text(encoding="utf-8")
    statements = [s.strip() for s in sql.split(";") if s.strip()]
    for statement in statements:
        body = "\n".join(line for line in statement.splitlines() if not line.lstrip().startswith("--"))
        assert re.fullmatch(r"ALTER TABLE \w+ (ADD COLUMN IF NOT EXISTS \w+ .+|ALTER COLUMN \w+ DROP NOT NULL)",
                            body.strip(), re.S), body


def test_014_alters_only_columns_it_first_ensures_exist():
    # On a fresh database these legacy columns don't exist, so ALTER COLUMN would fail
    # unless the same file adds them first.
    sql = LEGACY_014.read_text(encoding="utf-8")
    added = set()
    for table, verb, column in re.findall(
            r"ALTER TABLE (\w+) (ADD COLUMN IF NOT EXISTS|ALTER COLUMN) (\w+)", sql):
        if verb.startswith("ADD"):
            added.add((table, column))
        else:
            assert (table, column) in added, f"{table}.{column} altered before it is added"


def test_014_adds_status_history_columns_the_code_writes():
    sql = LEGACY_014.read_text(encoding="utf-8")
    for column in ("reason", "source"):
        assert f"ALTER TABLE sales_enquiry_status_history ADD COLUMN IF NOT EXISTS {column} " in sql
