"""DD-020: POST /auth/refresh renews a valid token (sliding session). An expired or
missing token is refused, so an idle session still ends."""
from datetime import datetime, timedelta, timezone

import jwt
from fastapi.testclient import TestClient

from app.api.v1.endpoints import auth as auth_endpoints
from app.core.config import settings
from app.db.session import get_db
from app.main import app
from app.modules.auth.security import create_access_token, decode_access_token
from tests.conftest import FakeDB

API = "/api/v1"
USER_ID = "a2000000-0000-4000-8000-000000000001"


def _client(monkeypatch, status="Active"):
    app.dependency_overrides.clear()
    app.dependency_overrides[get_db] = lambda: FakeDB()
    user = {"user_id": USER_ID, "name": "Asha", "email": "a@example.test", "role": "Sales", "status": status}
    monkeypatch.setattr(auth_endpoints, "get_user_by_id", lambda db, user_id: user if user_id == USER_ID else None)
    return TestClient(app)


def _expired_token():
    payload = {"sub": USER_ID, "exp": datetime.now(timezone.utc) - timedelta(seconds=5)}
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def test_refresh_returns_a_new_token_with_the_full_lifetime(monkeypatch):
    client = _client(monkeypatch)
    old = jwt.encode({"sub": USER_ID, "exp": datetime.now(timezone.utc) + timedelta(minutes=2)},
                     settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    response = client.post(f"{API}/auth/refresh", headers={"Authorization": f"Bearer {old}"})
    app.dependency_overrides.clear()
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["token_type"] == "bearer"
    payload = decode_access_token(body["access_token"])
    assert payload["sub"] == USER_ID
    remaining = payload["exp"] - datetime.now(timezone.utc).timestamp()
    assert remaining > settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60 - 30


def test_expired_token_cannot_be_refreshed(monkeypatch):
    client = _client(monkeypatch)
    response = client.post(f"{API}/auth/refresh", headers={"Authorization": f"Bearer {_expired_token()}"})
    app.dependency_overrides.clear()
    assert response.status_code == 401


def test_refresh_needs_a_token(monkeypatch):
    client = _client(monkeypatch)
    response = client.post(f"{API}/auth/refresh")
    app.dependency_overrides.clear()
    assert response.status_code in (401, 403)


def test_inactive_user_cannot_refresh(monkeypatch):
    client = _client(monkeypatch, status="Inactive")
    token = create_access_token(USER_ID)
    response = client.post(f"{API}/auth/refresh", headers={"Authorization": f"Bearer {token}"})
    app.dependency_overrides.clear()
    assert response.status_code == 403


def test_unknown_user_cannot_refresh(monkeypatch):
    client = _client(monkeypatch)
    token = create_access_token("a2000000-0000-4000-8000-0000000000ff")
    response = client.post(f"{API}/auth/refresh", headers={"Authorization": f"Bearer {token}"})
    app.dependency_overrides.clear()
    assert response.status_code == 401
