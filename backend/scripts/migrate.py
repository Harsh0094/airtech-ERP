"""Apply the project's ordered PostgreSQL SQL migrations."""
from pathlib import Path
import sys

backend_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend_root))

import psycopg
from app.core.config import settings


def main():
    if not settings.DATABASE_URL:
        raise SystemExit("DATABASE_URL is missing. Set it in backend/.env before migrating.")
    migrations = sorted((backend_root / "migrations").glob("*.sql"))
    if not migrations:
        raise SystemExit("No SQL migrations found.")
    database_url = settings.DATABASE_URL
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
                print(f"skip {path.name}")
                continue
            with connection.transaction():
                source = path.read_text(encoding="utf-8")
                for statement in source.split(";"):
                    if statement.strip():
                        connection.execute(statement)
                connection.execute(
                    "INSERT INTO app_schema_migrations(name) VALUES (%s)", (path.name,)
                )
            print(f"applied {path.name}")


if __name__ == "__main__":
    main()
