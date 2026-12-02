"""GET /auth/users: the assignee picker for enquiry assignment (PRD §6),
and CORS for the browser frontend."""
import pytest

from app.api.v1.endpoints import auth as auth_endpoints

API = "/api/v1"

USERS = [
    {"user_id": "u-1", "name": "Asha Sales", "email": "asha@example.test", "role": "Sales"},
    {"user_id": "u-2", "name": "Ravi Sales", "email": "ravi@example.test", "role": "Sales"},
]


@pytest.mark.parametrize("role", ["Admin", "Sales Manager", "SDE"])
def test_assigning_roles_can_list_users(client_as, monkeypatch, role):
    monkeypatch.setattr(auth_endpoints, "list_users", lambda db, role=None: USERS)

    response = client_as(role).get(f"{API}/auth/users")

    assert response.status_code == 200, response.text
    assert response.json() == [{**u, "mobile": None, "tel": None} for u in USERS]


@pytest.mark.parametrize("role", ["Sales", "Store Team", "Order / Store", "Accounts"])
def test_other_roles_cannot_list_users(client_as, role):
    response = client_as(role).get(f"{API}/auth/users")

    assert response.status_code == 403


def test_list_users_requires_authentication(client_as):
    response = client_as(None).get(f"{API}/auth/users")

    assert response.status_code in (401, 403)


def test_role_filter_reaches_sql_and_only_active_users_are_selected(client_as, fake_db):
    response = client_as("Sales Manager").get(f"{API}/auth/users", params={"role": "Sales"})

    assert response.status_code == 200, response.text
    sql, params = fake_db.statements[-1]
    assert "FROM users" in sql
    assert "'active'" in sql
    assert params == {"role": "Sales"}


def test_role_filter_rejects_unknown_role(client_as):
    response = client_as("Sales Manager").get(f"{API}/auth/users", params={"role": "Customer"})

    assert response.status_code == 422


def test_cors_allows_the_vite_dev_server(client_as):
    response = client_as(None).options(
        f"{API}/auth/login",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,authorization",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
