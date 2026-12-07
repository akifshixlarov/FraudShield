"""API integration and RBAC/IDOR tests for Phase 5 dashboard summary endpoint."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from contextlib import contextmanager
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
from app.models.customer import Customer
from app.models.fraud_alert import FraudAlert
from app.models.fraud_case import FraudCase
from app.models.login_event import LoginEvent
from app.models.risk_assessment import RiskAssessment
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
    """Seed admin and two analyst users."""
    admin = User(
        username="admin_p5",
        email="admin_p5@example.test",
        password_hash="hashed",
        role=UserRole.ADMIN,
        is_active=True,
    )
    analyst1 = User(
        username="analyst1_p5",
        email="analyst1_p5@example.test",
        password_hash="hashed",
        role=UserRole.ANALYST,
        is_active=True,
    )
    analyst2 = User(
        username="analyst2_p5",
        email="analyst2_p5@example.test",
        password_hash="hashed",
        role=UserRole.ANALYST,
        is_active=True,
    )
    sqlite_session.add_all([admin, analyst1, analyst2])
    sqlite_session.commit()
    sqlite_session.refresh(admin)
    sqlite_session.refresh(analyst1)
    sqlite_session.refresh(analyst2)
    return {"admin": admin, "analyst1": analyst1, "analyst2": analyst2}


@pytest.fixture()
def client_as(sqlite_session: Session) -> Generator[callable, None, None]:
    """Return a context manager factory that authenticates TestClient as a given User."""

    def _override_db() -> Generator[Session, None, None]:
        yield sqlite_session

    @contextmanager
    def _factory(user: User | None = None) -> Generator[TestClient, None, None]:
        app.dependency_overrides[get_db] = _override_db
        if user is not None:
            app.dependency_overrides[get_current_active_user] = lambda: user
        else:
            app.dependency_overrides.pop(get_current_active_user, None)
        with TestClient(app) as tc:
            yield tc

    try:
        yield _factory
    finally:
        app.dependency_overrides.clear()


def _seed_customer_and_account(db: Session, tag: str) -> tuple[Customer, Account]:
    uid = uuid.uuid4().hex[:8]
    customer = Customer(
        customer_reference=f"CUST-P5-{tag}-{uid}",
        first_name="Alex",
        last_name="Mercer",
        email=f"alex-{tag}-{uid}@example.test",
        phone_number="+994501112233",
        customer_status="ACTIVE",
    )
    db.add(customer)
    db.flush()

    account = Account(
        customer_id=customer.id,
        account_reference=f"ACC-P5-{tag}-{uid}",
        account_type="CHECKING",
        currency="USD",
        account_status="ACTIVE",
    )
    db.add(account)
    db.flush()
    return customer, account


def test_dashboard_summary_requires_authentication(client_as) -> None:
    """GET /api/v1/dashboard/summary returns 401 when unauthenticated."""
    with client_as(None) as client:
        response = client.get("/api/v1/dashboard/summary")
    assert response.status_code == 401


def test_dashboard_summary_aggregates_real_counts(
    sqlite_session: Session,
    users: dict[str, User],
    client_as,
) -> None:
    """GET /api/v1/dashboard/summary returns accurate DB aggregates and recent items."""
    cust1, acc1 = _seed_customer_and_account(sqlite_session, "c1")
    cust2, acc2 = _seed_customer_and_account(sqlite_session, "c2")
    cust3, _ = _seed_customer_and_account(sqlite_session, "c3")

    txn1 = Transaction(
        transaction_reference=f"TXN-P5-{uuid.uuid4().hex[:8]}",
        customer_id=cust1.id,
        account_id=acc1.id,
        amount=Decimal("2500.00"),
        currency="USD",
        merchant_name="Wire Transfer",
        merchant_category="FINANCIAL",
        transaction_type="TRANSFER",
        transaction_channel="ONLINE",
        transaction_status="COMPLETED",
        country_code="DE",
        city="Berlin",
        transaction_timestamp=NOW,
    )
    txn2 = Transaction(
        transaction_reference=f"TXN-P5-{uuid.uuid4().hex[:8]}",
        customer_id=cust2.id,
        account_id=acc2.id,
        amount=Decimal("120.00"),
        currency="USD",
        merchant_name="Coffee Shop",
        merchant_category="FOOD",
        transaction_type="PURCHASE",
        transaction_channel="POS",
        transaction_status="COMPLETED",
        country_code="US",
        city="New York",
        transaction_timestamp=NOW,
    )
    login1 = LoginEvent(
        customer_id=cust1.id,
        ip_address="203.0.113.10",
        country_code="DE",
        city="Berlin",
        authentication_method="PASSWORD",
        authentication_status="SUCCESS",
        event_timestamp=NOW,
    )
    sqlite_session.add_all([txn1, txn2, login1])

    # cust1: latest RiskAssessment is HIGH (plus CRITICAL alert)
    # cust2: latest RiskAssessment is LOW (older one was HIGH, should NOT count as high risk)
    # cust3: no RiskAssessment, but has HIGH alert (counts as high risk)
    ra_cust1 = RiskAssessment(
        customer_id=cust1.id,
        overall_score=72,
        risk_level="HIGH",
        contributing_rule_codes=["TXN_HIGH_AMOUNT"],
        rule_contributions=[],
        correlation_contribution=0,
        correlation_ids=[],
        explanation="High value transfer",
        evaluated_at=NOW,
    )
    ra_cust2_old = RiskAssessment(
        customer_id=cust2.id,
        overall_score=70,
        risk_level="HIGH",
        contributing_rule_codes=["TXN_HIGH_AMOUNT"],
        rule_contributions=[],
        correlation_contribution=0,
        correlation_ids=[],
        explanation="Older high assessment",
        evaluated_at=NOW - timedelta(days=2),
    )
    ra_cust2_latest = RiskAssessment(
        customer_id=cust2.id,
        overall_score=15,
        risk_level="LOW",
        contributing_rule_codes=[],
        rule_contributions=[],
        correlation_contribution=0,
        correlation_ids=[],
        explanation="Latest low assessment",
        evaluated_at=NOW,
    )
    sqlite_session.add_all([ra_cust1, ra_cust2_old, ra_cust2_latest])

    alert_critical = FraudAlert(
        customer_id=cust1.id,
        dedup_key=f"dedup-p5-1-{uuid.uuid4().hex[:6]}",
        related_transaction_ids=[str(txn1.id)],
        related_rule_codes=["TXN_HIGH_AMOUNT"],
        risk_score=90,
        risk_level="CRITICAL",
        priority="CRITICAL",
        status="NEW",
        title="Critical Wire Alert",
        description="Critical alert",
        created_at=NOW - timedelta(days=1),
        updated_at=NOW - timedelta(days=1),
    )
    alert_high = FraudAlert(
        customer_id=cust3.id,
        dedup_key=f"dedup-p5-2-{uuid.uuid4().hex[:6]}",
        related_transaction_ids=[],
        related_rule_codes=["ATO_NEW_DEVICE"],
        risk_score=75,
        risk_level="HIGH",
        priority="HIGH",
        status="ACKNOWLEDGED",
        title="High Risk Login Alert",
        description="High alert",
        created_at=NOW,
        updated_at=NOW,
    )
    alert_low = FraudAlert(
        customer_id=cust2.id,
        dedup_key=f"dedup-p5-3-{uuid.uuid4().hex[:6]}",
        related_transaction_ids=[str(txn2.id)],
        related_rule_codes=[],
        risk_score=20,
        risk_level="LOW",
        priority="LOW",
        status="RESOLVED",
        title="Low Risk Alert",
        description="Low alert",
        created_at=NOW,
        updated_at=NOW,
    )
    sqlite_session.add_all([alert_critical, alert_high, alert_low])
    sqlite_session.flush()

    case_open = FraudCase(
        case_reference=f"CASE-P5-{uuid.uuid4().hex[:8]}",
        customer_id=cust1.id,
        primary_alert_id=alert_critical.id,
        assigned_analyst_id=users["analyst1"].id,
        created_by=users["admin"].id,
        title="Open Case",
        description="Investigating critical alert",
        priority="CRITICAL",
        status="OPEN",
    )
    case_in_progress = FraudCase(
        case_reference=f"CASE-P5-{uuid.uuid4().hex[:8]}",
        customer_id=cust3.id,
        primary_alert_id=alert_high.id,
        assigned_analyst_id=users["analyst2"].id,
        created_by=users["admin"].id,
        title="In Progress Case",
        description="Investigating high alert",
        priority="HIGH",
        status="IN_PROGRESS",
    )
    case_resolved = FraudCase(
        case_reference=f"CASE-P5-{uuid.uuid4().hex[:8]}",
        customer_id=cust2.id,
        primary_alert_id=alert_low.id,
        assigned_analyst_id=None,
        created_by=users["admin"].id,
        title="Resolved Case",
        description="Resolved low alert",
        priority="LOW",
        status="RESOLVED",
        resolution_outcome="FALSE_POSITIVE",
        resolution_explanation="Legitimate coffee purchase.",
    )
    sqlite_session.add_all([case_open, case_in_progress, case_resolved])
    sqlite_session.commit()

    with client_as(users["admin"]) as client:
        response = client.get(
            "/api/v1/dashboard/summary",
            headers={"Origin": "http://localhost:5173"},
        )

    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"
    data = response.json()

    assert data["total_alerts"] == 3
    assert data["new_alerts"] == 1
    assert data["critical_alerts"] == 1
    assert data["high_risk_customers"] == 2
    assert data["open_cases"] == 1
    assert data["in_progress_cases"] == 1
    assert data["resolved_cases"] == 1
    assert data["total_transactions"] == 2
    assert data["total_login_events"] == 1

    risk_map = {item["label"]: item["count"] for item in data["alerts_by_risk_level"]}
    assert risk_map == {"LOW": 1, "MEDIUM": 0, "HIGH": 1, "CRITICAL": 1}

    assert sum(item["count"] for item in data["alerts_over_time"]) == 3
    assert len(data["alerts_over_time"]) == 2

    case_status_map = {item["label"]: item["count"] for item in data["cases_by_status"]}
    assert case_status_map["OPEN"] == 1
    assert case_status_map["IN_PROGRESS"] == 1
    assert case_status_map["RESOLVED"] == 1

    assert len(data["recent_alerts"]) == 3
    assert len(data["recent_cases"]) == 3


def test_dashboard_summary_analyst_idor_case_scoping(
    sqlite_session: Session,
    users: dict[str, User],
    client_as,
) -> None:
    """Non-admin analysts only see unassigned or own assigned cases in counts and recent_cases."""
    cust, _ = _seed_customer_and_account(sqlite_session, "idor")

    case_unassigned = FraudCase(
        case_reference=f"CASE-IDOR-U-{uuid.uuid4().hex[:6]}",
        customer_id=cust.id,
        assigned_analyst_id=None,
        created_by=users["admin"].id,
        title="Unassigned Case",
        description="Unassigned",
        priority="MEDIUM",
        status="OPEN",
    )
    case_analyst1 = FraudCase(
        case_reference=f"CASE-IDOR-A1-{uuid.uuid4().hex[:6]}",
        customer_id=cust.id,
        assigned_analyst_id=users["analyst1"].id,
        created_by=users["admin"].id,
        title="Analyst 1 Case",
        description="Owned by analyst1",
        priority="HIGH",
        status="IN_PROGRESS",
    )
    case_analyst2 = FraudCase(
        case_reference=f"CASE-IDOR-A2-{uuid.uuid4().hex[:6]}",
        customer_id=cust.id,
        assigned_analyst_id=users["analyst2"].id,
        created_by=users["admin"].id,
        title="Analyst 2 Case",
        description="Owned by analyst2",
        priority="CRITICAL",
        status="RESOLVED",
        resolution_outcome="FRAUD_CONFIRMED",
        resolution_explanation="Confirmed fraud.",
    )
    sqlite_session.add_all([case_unassigned, case_analyst1, case_analyst2])
    sqlite_session.commit()

    with client_as(users["analyst1"]) as client:
        analyst1_resp = client.get("/api/v1/dashboard/summary")
    assert analyst1_resp.status_code == 200
    a1_data = analyst1_resp.json()

    assert a1_data["open_cases"] == 1
    assert a1_data["in_progress_cases"] == 1
    assert a1_data["resolved_cases"] == 0
    a1_case_ids = {item["id"] for item in a1_data["recent_cases"]}
    assert str(case_unassigned.id) in a1_case_ids
    assert str(case_analyst1.id) in a1_case_ids
    assert str(case_analyst2.id) not in a1_case_ids

    with client_as(users["admin"]) as client:
        admin_resp = client.get("/api/v1/dashboard/summary")
    assert admin_resp.status_code == 200
    admin_data = admin_resp.json()
    assert admin_data["open_cases"] == 1
    assert admin_data["in_progress_cases"] == 1
    assert admin_data["resolved_cases"] == 1
    assert len(admin_data["recent_cases"]) == 3
