"""Role-based access control (RBAC) tests for ADMIN, ANALYST, and unauthenticated callers."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.usefixtures("seeded_module")

READ_ENDPOINTS = (
    "/api/v1/auth/me",
    "/api/v1/customers",
    "/api/v1/accounts",
    "/api/v1/cards",
    "/api/v1/devices",
    "/api/v1/beneficiaries",
    "/api/v1/transactions",
    "/api/v1/login-events",
    "/api/v1/fraud-rules",
)


@pytest.mark.parametrize("path", [*READ_ENDPOINTS, "/api/v1/users"])
def test_unauthenticated_requests_return_401(client: TestClient, path: str) -> None:
    """All protected endpoints reject unauthenticated requests with 401 Unauthorized."""
    response = client.get(path)
    assert response.status_code == 401


def test_unauthenticated_mutations_return_401(client: TestClient) -> None:
    """Admin-only mutation endpoints reject unauthenticated callers with 401."""
    assert client.post("/api/v1/users", json={}).status_code == 401
    assert client.post("/api/v1/fraud-rules", json={}).status_code == 401
    assert client.patch(f"/api/v1/fraud-rules/{uuid.uuid4()}", json={}).status_code == 401


@pytest.mark.parametrize("path", READ_ENDPOINTS)
def test_analyst_allowed_on_read_endpoints(
    client: TestClient, analyst_headers: dict[str, str], path: str
) -> None:
    """ANALYST role can read all operational fraud telemetry and rule endpoints."""
    response = client.get(path, headers=analyst_headers)
    assert response.status_code == 200


def test_analyst_forbidden_on_admin_endpoints(
    client: TestClient, analyst_headers: dict[str, str], admin_headers: dict[str, str]
) -> None:
    """ANALYST role receives 403 Forbidden on user management and fraud rule mutations."""
    assert client.get("/api/v1/users", headers=analyst_headers).status_code == 403

    new_user_payload = {
        "username": f"blocked_{uuid.uuid4().hex[:6]}",
        "email": f"blocked_{uuid.uuid4().hex[:6]}@fraudshield.example.com",
        "password": "StrongPassword!2026",
        "role": "ANALYST",
    }
    assert client.post("/api/v1/users", json=new_user_payload, headers=analyst_headers).status_code == 403

    rule_payload = {
        "rule_code": "RULE_BLOCKED_ANALYST",
        "rule_name": "Blocked Rule",
        "description": "Analysts must not create fraud rules.",
        "rule_category": "VELOCITY",
        "default_risk_score": 50,
        "is_enabled": True,
    }
    assert (
        client.post("/api/v1/fraud-rules", json=rule_payload, headers=analyst_headers).status_code
        == 403
    )

    rules_resp = client.get("/api/v1/fraud-rules", headers=admin_headers)
    rule_id = rules_resp.json()["items"][0]["id"]
    assert (
        client.patch(
            f"/api/v1/fraud-rules/{rule_id}",
            json={"is_enabled": False},
            headers=analyst_headers,
        ).status_code
        == 403
    )


def test_admin_allowed_on_all_endpoints_including_mutations(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    """ADMIN role can access all read endpoints, create users, and create/update fraud rules."""
    for path in [*READ_ENDPOINTS, "/api/v1/users"]:
        assert client.get(path, headers=admin_headers).status_code == 200

    tag = uuid.uuid4().hex[:8]
    create_user_resp = client.post(
        "/api/v1/users",
        json={
            "username": f"new_analyst_{tag}",
            "email": f"new_analyst_{tag}@fraudshield.example.com",
            "password": "AdminCreated!2026",
            "role": "ANALYST",
            "employee_code": f"EMP-{tag}",
            "display_name": "Created Analyst",
            "department": "Fraud Operations",
        },
        headers=admin_headers,
    )
    assert create_user_resp.status_code == 201
    created_user = create_user_resp.json()
    assert created_user["username"] == f"new_analyst_{tag}"
    assert "password_hash" not in created_user
    assert created_user["analyst_profile"]["employee_code"] == f"EMP-{tag}"

    create_rule_resp = client.post(
        "/api/v1/fraud-rules",
        json={
            "rule_code": f"RULE_QA_{tag.upper()}",
            "rule_name": "QA Test Fraud Rule",
            "description": "Created by ADMIN during RBAC test execution.",
            "rule_category": "VELOCITY",
            "default_risk_score": 88,
            "is_enabled": True,
        },
        headers=admin_headers,
    )
    assert create_rule_resp.status_code == 201
    created_rule = create_rule_resp.json()
    assert created_rule["rule_code"] == f"RULE_QA_{tag.upper()}"

    patch_rule_resp = client.patch(
        f"/api/v1/fraud-rules/{created_rule['id']}",
        json={"default_risk_score": 92, "is_enabled": False},
        headers=admin_headers,
    )
    assert patch_rule_resp.status_code == 200
    patched_rule = patch_rule_resp.json()
    assert patched_rule["default_risk_score"] == 92
    assert patched_rule["is_enabled"] is False
