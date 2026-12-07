"""Authentication and JWT security tests."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.models import User, UserRole

pytestmark = pytest.mark.usefixtures("seeded_module")


def test_login_admin_success(client: TestClient) -> None:
    """Admin user can log in and receive a valid bearer token."""
    settings = get_settings()
    response = client.post(
        "/api/v1/auth/login",
        data={
            "username": settings.seed_admin_username,
            "password": settings.seed_admin_password,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str) and len(body["access_token"]) > 20
    assert body["expires_in"] > 0


def test_login_analyst_success(client: TestClient) -> None:
    """Analyst user can log in and receive a valid bearer token."""
    settings = get_settings()
    response = client.post(
        "/api/v1/auth/login",
        data={
            "username": settings.seed_analyst1_username,
            "password": settings.seed_analyst1_password,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str) and len(body["access_token"]) > 20


def test_login_wrong_password_returns_401(client: TestClient) -> None:
    """Incorrect password returns 401 Unauthorized."""
    settings = get_settings()
    response = client.post(
        "/api/v1/auth/login",
        data={
            "username": settings.seed_admin_username,
            "password": "WrongPassword!999",
        },
    )
    assert response.status_code == 401


def test_login_unknown_user_returns_401(client: TestClient) -> None:
    """Unknown username returns 401 Unauthorized."""
    response = client.post(
        "/api/v1/auth/login",
        data={
            "username": "nonexistent_user_xyz",
            "password": "SomePassword!2026",
        },
    )
    assert response.status_code == 401


def test_login_inactive_user_returns_403(client: TestClient, db_session: Session) -> None:
    """Inactive user account is rejected with 403 Forbidden on login and protected routes."""
    tag = uuid.uuid4().hex[:8]
    password = "InactiveUser!2026"
    inactive_user = User(
        username=f"inactive_{tag}",
        email=f"inactive_{tag}@fraudshield.example.com",
        password_hash=hash_password(password),
        role=UserRole.ANALYST,
        is_active=False,
    )
    db_session.add(inactive_user)
    db_session.flush()

    login_resp = client.post(
        "/api/v1/auth/login",
        data={"username": inactive_user.username, "password": password},
    )
    assert login_resp.status_code == 403

    token, _ = create_access_token(
        subject=str(inactive_user.id),
        role=inactive_user.role.value,
    )
    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_resp.status_code == 403


def test_invalid_token_returns_401(client: TestClient) -> None:
    """Malformed or tampered JWT returns 401 Unauthorized."""
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not.a.valid.jwt.token"},
    )
    assert response.status_code == 401


def test_expired_token_returns_401(client: TestClient) -> None:
    """Expired JWT returns 401 Unauthorized."""
    expired_token, _ = create_access_token(
        subject=str(uuid.uuid4()),
        role=UserRole.ANALYST.value,
        expires_delta=timedelta(seconds=-10),
    )
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert response.status_code == 401


def test_auth_me_returns_profile_without_password_hash(
    client: TestClient, analyst_headers: dict[str, str]
) -> None:
    """GET /api/v1/auth/me returns current user profile and never exposes password_hash."""
    settings = get_settings()
    response = client.get("/api/v1/auth/me", headers=analyst_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["username"] == settings.seed_analyst1_username
    assert body["role"] == "ANALYST"
    assert body["is_active"] is True
    assert "password_hash" not in body
    assert body["analyst_profile"] is not None


def test_auth_logout_stateless_acknowledgement(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    """POST /api/v1/auth/logout returns 200 stateless client-discard acknowledgement."""
    response = client.post("/api/v1/auth/logout", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["strategy"] == "stateless_client_discard"
    assert "Logout acknowledged" in body["message"]
