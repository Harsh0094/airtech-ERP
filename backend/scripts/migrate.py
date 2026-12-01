"""Apply the project's ordered PostgreSQL SQL migrations."""
from pathlib import Path
import sys

backend_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend_root))

import psycopg

MIGRATIONS_DIR = backend_root / "migrations"


def apply_migrations(database_url, log=print):
    """Apply every pending migrations/*.sql file, in filename order, to database_url."""
    migrations = sorted(MIGRATIONS_DIR.glob("*.sql"))
    if not migrations:
        raise SystemExit("No SQL migrations found.")
    if database_url.startswith("postgresql+psycopg://"):
        database_url = database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(database_url) as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS app_schema_migrations (
            name TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        for path in migrations:
            applied = connection.execute(
                "SELECT 1 FROM app_schema_migrations WHERE name=%s", (path.name,)
            ).fetchone()
            if applied:
                log(f"skip {path.name}")
                continue
            with connection.transaction():
                source = path.read_text(encoding="utf-8")
                for statement in source.split(";"):
                    if statement.strip():
                        connection.execute(statement)
                connection.execute(
                    "INSERT INTO app_schema_migrations(name) VALUES (%s)", (path.name,)
                )
            log(f"applied {path.name}")


def main():
    from app.core.config import settings

    if not settings.DATABASE_URL:
        raise SystemExit("DATABASE_URL is missing. Set it in backend/.env before migrating.")
    apply_migrations(settings.DATABASE_URL)


if __name__ == "__main__":
    main()
