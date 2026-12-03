"""Shared fixtures.

These tests do not need PostgreSQL. The DB session is replaced with a recording
fake and the authenticated user is injected through dependency overrides, so the
suite exercises the real routers, role guards, schemas and service logic.
"""
import os
import sys
from pathlib import Path

# Environment variables take precedence over backend/.env, which keeps the
# suite hermetic: no engine is created and tokens use a throwaway secret.
os.environ["DATABASE_URL"] = ""
os.environ["JWT_SECRET_KEY"] = "test-secret-not-for-production-use-0000"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi.testclient import TestClient

from app.db.session import get_db
from app.main import app
from app.modules.auth import dependencies


class FakeResult:
    def __init__(self, rows=None):
        self._rows = rows or []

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
        return None

    def scalar(self):
        return None


class FakeDB:
    """Records every SQL statement and its parameters."""

    def __init__(self):
        self.statements = []
        self.commits = 0

    def execute(self, statement, params=None):
        self.statements.append((str(statement), params or {}))
        return FakeResult()

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass

    def close(self):
        pass


@pytest.fixture
def fake_db():
    return FakeDB()


@pytest.fixture
def client_as(fake_db, monkeypatch):
    """Return a TestClient factory authenticated as a user with the given role.

    Pass role=None for an unauthenticated client.
    """

    def make(role):
        app.dependency_overrides.clear()
        app.dependency_overrides[get_db] = lambda: fake_db
        if role is not None:
            user = {
                "user_id": "00000000-0000-0000-0000-000000000001",
                "name": f"Test {role}",
                "email": "user@example.test",
                "role": role,
                "status": "Active",
            }
            app.dependency_overrides[dependencies.get_current_user_id] = lambda: user["user_id"]
            monkeypatch.setattr(dependencies, "get_user_by_id", lambda db, user_id: user)
        return TestClient(app)

    yield make
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# End-to-end fixtures: a real PostgreSQL database with every migration applied.
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def e2e_database_url():
    """URL of a migrated PostgreSQL database (see tests/pg_server.py)."""
    from scripts.migrate import apply_migrations
    from tests.pg_server import PostgresUnavailable, postgres_database

    try:
        context = postgres_database()
        url = context.__enter__()
    except PostgresUnavailable as exc:
        pytest.skip(f"PostgreSQL is not available for e2e tests: {exc}")
    try:
        apply_migrations(url, log=lambda message: None)
        yield url
    finally:
        context.__exit__(None, None, None)


@pytest.fixture
def e2e_client(e2e_database_url):
    """A TestClient backed by the real database. Authentication is not stubbed:
    callers log in through /auth/login and send bearer tokens."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(e2e_database_url.replace("postgresql://", "postgresql+psycopg://", 1))
    make_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def real_db():
        session = make_session()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides.clear()
    app.dependency_overrides[get_db] = real_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
