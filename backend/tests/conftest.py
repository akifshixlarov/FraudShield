"""Shared Pytest fixtures for FraudShield Phase 1 tests."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.init_db import seed_database
from app.db.session import get_db
from app.main import app

BACKEND_DIR = Path(__file__).resolve().parent.parent


def get_test_database_url() -> str:
    """Resolve the dedicated test database URL, never falling back to the dev DB."""
    settings = get_settings()
    url = os.getenv("TEST_DATABASE_URL", settings.test_database_url)
    if url == settings.database_url and "test" not in url.lower():
        raise RuntimeError(
            "Refusing to run tests against the development database. "
            "Set TEST_DATABASE_URL to a dedicated test database."
        )
    return url


@pytest.fixture(scope="session")
def test_engine() -> Generator[Engine, None, None]:
    """Create a SQLAlchemy engine bound to the dedicated test database."""
    test_url = get_test_database_url()
    engine = create_engine(test_url, pool_pre_ping=True)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture(scope="session", autouse=True)
def apply_test_migrations(test_engine: Engine) -> None:
    """Ensure the dedicated test database has the latest Alembic schema applied."""
    test_url = get_test_database_url()
    env = {**os.environ, "DATABASE_URL": test_url}
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(BACKEND_DIR),
        env=env,
        check=True,
    )
    # Verify connectivity after migration
    with test_engine.connect() as conn:
        conn.execute(text("SELECT 1"))


@pytest.fixture(scope="module")
def seeded_module(test_engine: Engine) -> Generator[None, None, None]:
    """Reset and seed the test database once per test module."""
    with Session(bind=test_engine) as session:
        seed_database(session, reset=True)
    yield


@pytest.fixture()
def db_session(test_engine: Engine) -> Generator[Session, None, None]:
    """Provide a per-test isolated SQLAlchemy session backed by a rolled-back transaction."""
    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient with get_db overridden to use the isolated test session."""

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _login_and_get_token(client: TestClient, username: str, password: str) -> str:
    """Authenticate via /api/v1/auth/login and return the bearer access token."""
    response = client.post(
        "/api/v1/auth/login",
        data={"username": username, "password": password},
    )
    assert response.status_code == 200, f"Login failed for {username}: {response.text}"
    return response.json()["access_token"]


@pytest.fixture()
def admin_token(client: TestClient, seeded_module: None) -> str:
    """Return a valid JWT access token for the seeded ADMIN user."""
    settings = get_settings()
    return _login_and_get_token(
        client, settings.seed_admin_username, settings.seed_admin_password
    )


@pytest.fixture()
def analyst_token(client: TestClient, seeded_module: None) -> str:
    """Return a valid JWT access token for the seeded ANALYST user."""
    settings = get_settings()
    return _login_and_get_token(
        client, settings.seed_analyst1_username, settings.seed_analyst1_password
    )


@pytest.fixture()
def admin_headers(admin_token: str) -> dict[str, str]:
    """Return Authorization headers for the seeded ADMIN user."""
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture()
def analyst_headers(analyst_token: str) -> dict[str, str]:
    """Return Authorization headers for the seeded ANALYST user."""
    return {"Authorization": f"Bearer {analyst_token}"}
