"""API integration and RBAC tests for Phase 3 endpoints (/risk, /correlation, /alerts)."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401 - register all ORM models on Base.metadata
from app.core.dependencies import get_current_active_user
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.account import Account
from app.models.beneficiary import Beneficiary
from app.models.customer import Customer
from app.models.device import Device
from app.models.fraud_rule import FraudRule
from app.models.login_event import LoginEvent
from app.models.transaction import Transaction
from app.models.user import User, UserRole

NOW = datetime.now(timezone.utc)


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw) -> str:
    return "JSON"


@compiles(UUID, "sqlite")
def _compile_uuid_sqlite(type_, compiler, **kw) -> str:
    return "CHAR(36)"


@pytest.fixture(scope="session", autouse=True)
def apply_test_migrations() -> None:
    """Bypass PostgreSQL Alembic migrations for isolated SQLite FastAPI tests."""
    return None


@pytest.fixture()
def sqlite_session() -> Generator[Session, None, None]:
    """Create an isolated thread-safe in-memory SQLite session for FastAPI TestClient."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


@pytest.fixture()
def users(sqlite_session: Session) -> dict[str, User]:
    admin = User(
        username="admin_p3",
        email="admin_p3@example.test",
        password_hash="hashed",
        role=UserRole.ADMIN,
        is_active=True,
    )
    analyst = User(
        username="analyst_p3",
        email="analyst_p3@example.test",
        password_hash="hashed",
        role=UserRole.ANALYST,
        is_active=True,
    )
    sqlite_session.add_all([admin, analyst])
    sqlite_session.commit()
    sqlite_session.refresh(admin)
    sqlite_session.refresh(analyst)
    return {"admin": admin, "analyst": analyst}


@pytest.fixture()
def unauth_client(sqlite_session: Session) -> Generator[TestClient, None, None]:
    def _override_db() -> Generator[Session, None, None]:
        yield sqlite_session

    app.dependency_overrides[get_db] = _override_db
    try:
        with TestClient(app) as tc:
            yield tc
    finally:
        app.dependency_overrides.clear()


@pytest.fixture()
def analyst_client(
    sqlite_session: Session, users: dict[str, User]
) -> Generator[TestClient, None, None]:
    def _override_db() -> Generator[Session, None, None]:
        yield sqlite_session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_active_user] = lambda: users["analyst"]
    try:
        with TestClient(app) as tc:
            yield tc
    finally:
        app.dependency_overrides.clear()


@pytest.fixture()
def admin_client(
    sqlite_session: Session, users: dict[str, User]
) -> Generator[TestClient, None, None]:
    def _override_db() -> Generator[Session, None, None]:
        yield sqlite_session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_active_user] = lambda: users["admin"]
    try:
        with TestClient(app) as tc:
            yield tc
    finally:
        app.dependency_overrides.clear()


def _seed_suspicious_customer(db: Session) -> Customer:
    """Seed a customer with suspicious login -> new beneficiary -> high-value transfer."""
    uid = uuid.uuid4().hex[:8]
    customer = Customer(
        customer_reference=f"CUST-API-{uid}",
        first_name="Jane",
        last_name="Doe",
        email=f"jane-{uid}@example.test",
        phone_number="+994501112233",
        customer_status="ACTIVE",
    )
    db.add(customer)
    db.flush()

    account = Account(
        customer_id=customer.id,
        account_reference=f"ACC-API-{uid}",
        account_type="CHECKING",
        currency="USD",
        account_status="ACTIVE",
    )
    db.add(account)
    db.flush()

    rule_ato = FraudRule(
        rule_code="ATO_NEW_DEVICE",
        rule_name="Login from New Device",
        rule_category="ACCOUNT_TAKEOVER",
        description="Detects login from an untrusted or new device.",
        is_enabled=True,
        default_risk_score=35,
        parameters={},
    )
    rule_txn = FraudRule(
        rule_code="TXN_NEW_BENEFICIARY",
        rule_name="New Beneficiary High Transfer",
        rule_category="TRANSACTION",
        description="Detects transfer to newly added beneficiary.",
        is_enabled=True,
        default_risk_score=35,
        parameters={},
    )
    db.add_all([rule_ato, rule_txn])

    t0 = NOW - timedelta(minutes=30)
    untrusted_dev = Device(
        customer_id=customer.id,
        device_reference=f"DEV-API-{uid}",
        device_type="DESKTOP",
        operating_system="Linux",
        browser="Firefox",
        first_seen_at=t0,
        last_seen_at=t0,
        is_trusted=False,
    )
    db.add(untrusted_dev)
    db.flush()

    login = LoginEvent(
        customer_id=customer.id,
        device_id=untrusted_dev.id,
        ip_address="198.51.100.42",
        country_code="GB",
        city="London",
        authentication_method="PASSWORD",
        authentication_status="SUCCESS",
        event_timestamp=t0,
        created_at=t0,
    )
    ben = Beneficiary(
        customer_id=customer.id,
        beneficiary_reference=f"BEN-API-{uid}",
        beneficiary_name="New Recipient",
        bank_name="Offshore Bank",
        country_code="DE",
        is_active=True,
        created_at=t0 + timedelta(minutes=5),
    )
    db.add_all([login, ben])
    db.flush()

    tx = Transaction(
        transaction_reference=f"TX-API-{uid}",
        customer_id=customer.id,
        account_id=account.id,
        beneficiary_id=ben.id,
        amount=Decimal("5000.00"),
        currency="USD",
        merchant_name="Wire Transfer",
        merchant_category="TRANSFERS",
        transaction_type="BANK_TRANSFER",
        transaction_channel="WEB",
        transaction_status="APPROVED",
        country_code="DE",
        city="Berlin",
        transaction_timestamp=t0 + timedelta(minutes=10),
        created_at=t0 + timedelta(minutes=10),
    )
    db.add(tx)
    db.commit()
    db.refresh(customer)
    return customer


def test_phase3_endpoints_require_authentication(unauth_client: TestClient) -> None:
    missing = str(uuid.uuid4())
    assert unauth_client.post(f"/api/v1/risk/customers/{missing}/evaluate").status_code == 401
    assert unauth_client.get(f"/api/v1/risk/customers/{missing}/latest").status_code == 401
    assert unauth_client.get("/api/v1/risk/config").status_code == 401
    assert unauth_client.put("/api/v1/risk/config", json={}).status_code == 401
    assert (
        unauth_client.post(f"/api/v1/correlation/customers/{missing}/evaluate").status_code == 401
    )
    assert unauth_client.get(f"/api/v1/correlation/customers/{missing}").status_code == 401
    assert unauth_client.get("/api/v1/alerts").status_code == 401
    assert unauth_client.get(f"/api/v1/alerts/{missing}").status_code == 401
    assert unauth_client.post(f"/api/v1/alerts/{missing}/acknowledge").status_code == 401
    assert unauth_client.post(f"/api/v1/alerts/{missing}/resolve").status_code == 401


def test_risk_config_rbac_and_validation(
    sqlite_session: Session, users: dict[str, User]
) -> None:
    def _override_db() -> Generator[Session, None, None]:
        yield sqlite_session

    app.dependency_overrides[get_db] = _override_db
    try:
        # ANALYST can GET /risk/config but gets 403 on PUT /risk/config
        app.dependency_overrides[get_current_active_user] = lambda: users["analyst"]
        with TestClient(app) as client:
            get_resp = client.get("/api/v1/risk/config")
            assert get_resp.status_code == 200
            assert get_resp.json()["low_max"] == 29

            put_forbidden = client.put(
                "/api/v1/risk/config",
                json={"low_max": 25, "medium_max": 55, "high_max": 75},
            )
            assert put_forbidden.status_code == 403

        # ADMIN gets 200 on valid PUT /risk/config and 422 on invalid config
        app.dependency_overrides[get_current_active_user] = lambda: users["admin"]
        with TestClient(app) as client:
            invalid_resp = client.put(
                "/api/v1/risk/config",
                json={"low_max": 60, "medium_max": 50, "high_max": 79},
            )
            assert invalid_resp.status_code == 422

            valid_resp = client.put(
                "/api/v1/risk/config",
                json={
                    "low_max": 25,
                    "medium_max": 55,
                    "high_max": 75,
                    "category_cap": 70,
                    "diminishing_factor": 0.65,
                    "cross_category_bonus": 15,
                    "correlation_bonus_per_pattern": 10,
                    "correlation_bonus_cap": 25,
                    "rule_weight_overrides": {"ATO_NEW_DEVICE": 40},
                },
            )
            assert valid_resp.status_code == 200
            assert valid_resp.json()["low_max"] == 25
            assert valid_resp.json()["rule_weight_overrides"] == {"ATO_NEW_DEVICE": 40}

            refetched = client.get("/api/v1/risk/config")
            assert refetched.status_code == 200
            assert refetched.json()["category_cap"] == 70
    finally:
        app.dependency_overrides.clear()


def test_correlation_and_risk_evaluation_404_and_end_to_end(
    analyst_client: TestClient, sqlite_session: Session
) -> None:
    missing = str(uuid.uuid4())
    assert analyst_client.post(f"/api/v1/risk/customers/{missing}/evaluate").status_code == 404
    assert analyst_client.get(f"/api/v1/risk/customers/{missing}/latest").status_code == 404
    assert (
        analyst_client.post(f"/api/v1/correlation/customers/{missing}/evaluate").status_code == 404
    )
    assert analyst_client.get(f"/api/v1/correlation/customers/{missing}").status_code == 404

    customer = _seed_suspicious_customer(sqlite_session)

    # Correlation evaluation + paginated history
    corr_eval = analyst_client.post(f"/api/v1/correlation/customers/{customer.id}/evaluate")
    assert corr_eval.status_code == 200
    corr_body = corr_eval.json()
    assert corr_body["evaluated_patterns"] == 3
    assert corr_body["matched_count"] >= 1

    corr_list = analyst_client.get(
        f"/api/v1/correlation/customers/{customer.id}?limit=10&offset=0"
    )
    assert corr_list.status_code == 200
    assert corr_list.json()["total"] >= 1

    # Risk evaluation creates alert on first call, deduplicates on second call
    risk_eval_1 = analyst_client.post(f"/api/v1/risk/customers/{customer.id}/evaluate")
    assert risk_eval_1.status_code == 200
    body1 = risk_eval_1.json()
    assert body1["alert"] is not None
    assert body1["alert_created"] is True
    assert body1["alert_deduplicated"] is False
    assert body1["assessment"]["overall_score"] == body1["scoring"]["overall_score"]

    risk_eval_2 = analyst_client.post(f"/api/v1/risk/customers/{customer.id}/evaluate")
    assert risk_eval_2.status_code == 200
    body2 = risk_eval_2.json()
    assert body2["alert_created"] is False
    assert body2["alert_deduplicated"] is True
    assert body2["alert"]["id"] == body1["alert"]["id"]

    latest = analyst_client.get(f"/api/v1/risk/customers/{customer.id}/latest")
    assert latest.status_code == 200
    assert latest.json()["id"] == body2["assessment"]["id"]


def test_alerts_endpoints_filtering_pagination_lifecycle_and_errors(
    analyst_client: TestClient, sqlite_session: Session, users: dict[str, User]
) -> None:
    customer = _seed_suspicious_customer(sqlite_session)
    eval_resp = analyst_client.post(f"/api/v1/risk/customers/{customer.id}/evaluate")
    assert eval_resp.status_code == 200
    alert_data = eval_resp.json()["alert"]
    assert alert_data is not None
    alert_id = alert_data["id"]

    # 422 on invalid pagination
    assert analyst_client.get("/api/v1/alerts?limit=0").status_code == 422

    # 404 on missing alert
    missing = str(uuid.uuid4())
    assert analyst_client.get(f"/api/v1/alerts/{missing}").status_code == 404
    assert analyst_client.post(f"/api/v1/alerts/{missing}/acknowledge").status_code == 404
    assert analyst_client.post(f"/api/v1/alerts/{missing}/resolve").status_code == 404

    # List & filter
    listed = analyst_client.get(
        f"/api/v1/alerts?status=NEW&customer_id={customer.id}&limit=10&offset=0"
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["id"] == alert_id

    # Detail
    detail = analyst_client.get(f"/api/v1/alerts/{alert_id}")
    assert detail.status_code == 200
    assert detail.json()["status"] == "NEW"

    # 409 on invalid transition NEW -> RESOLVED
    invalid_resolve = analyst_client.post(
        f"/api/v1/alerts/{alert_id}/resolve",
        json={"resolution_note": "Premature"},
    )
    assert invalid_resolve.status_code == 409

    # 200 on NEW -> ACKNOWLEDGED
    ack = analyst_client.post(f"/api/v1/alerts/{alert_id}/acknowledge")
    assert ack.status_code == 200
    assert ack.json()["status"] == "ACKNOWLEDGED"
    assert ack.json()["acknowledged_by"] == str(users["analyst"].id)
    assert ack.json()["acknowledged_at"] is not None

    # 409 on ACKNOWLEDGED -> ACKNOWLEDGED
    assert analyst_client.post(f"/api/v1/alerts/{alert_id}/acknowledge").status_code == 409

    # 200 on ACKNOWLEDGED -> RESOLVED
    res = analyst_client.post(
        f"/api/v1/alerts/{alert_id}/resolve",
        json={"resolution_note": "Confirmed ATO + transfer"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "RESOLVED"
    assert res.json()["resolved_by"] == str(users["analyst"].id)
    assert res.json()["resolved_at"] is not None
    assert res.json()["resolution_note"] == "Confirmed ATO + transfer"

    # 409 on RESOLVED -> ACKNOWLEDGED and RESOLVED -> RESOLVED
    assert analyst_client.post(f"/api/v1/alerts/{alert_id}/acknowledge").status_code == 409
    assert analyst_client.post(f"/api/v1/alerts/{alert_id}/resolve").status_code == 409
