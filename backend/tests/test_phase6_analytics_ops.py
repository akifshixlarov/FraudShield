"""Phase 6 Analytics and Operational Metrics API & service tests (SQLite-isolated)."""

from __future__ import annotations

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

import app.models  # noqa: F401
from app.core.dependencies import get_current_active_user
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.account import Account
from app.models.customer import Customer
from app.models.device import Device
from app.models.fraud_alert import FraudAlert
from app.models.fraud_case import CaseAlertLink, FraudCase
from app.models.fraud_rule import FraudRule
from app.models.login_event import LoginEvent
from app.models.security_event import CustomerSecurityEvent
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
    return None


@pytest.fixture()
def sqlite_session() -> Generator[Session, None, None]:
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
def seeded_data(sqlite_session: Session) -> dict[str, object]:
    admin = User(
        username="admin_p6",
        email="admin_p6@example.test",
        password_hash="hashed",
        role=UserRole.ADMIN,
        is_active=True,
    )
    analyst1 = User(
        username="analyst1_p6",
        email="analyst1_p6@example.test",
        password_hash="hashed",
        role=UserRole.ANALYST,
        is_active=True,
    )
    analyst2 = User(
        username="analyst2_p6",
        email="analyst2_p6@example.test",
        password_hash="hashed",
        role=UserRole.ANALYST,
        is_active=True,
    )
    sqlite_session.add_all([admin, analyst1, analyst2])
    sqlite_session.flush()

    customer = Customer(
        customer_reference="CUST-P6-001",
        first_name="Synthetic",
        last_name="Customer",
        email="cust_p6@example.test",
        phone_number="+994500000006",
        customer_status="ACTIVE",
    )
    sqlite_session.add(customer)
    sqlite_session.flush()

    account = Account(
        customer_id=customer.id,
        account_reference="ACC-P6-001",
        account_type="CHECKING",
        currency="AZN",
        account_status="ACTIVE",
    )
    untrusted_device = Device(
        customer_id=customer.id,
        device_reference="DEV-P6-UNTRUSTED",
        device_type="MOBILE",
        operating_system="Android",
        browser="Chrome",
        first_seen_at=NOW - timedelta(hours=2),
        last_seen_at=NOW - timedelta(hours=1),
        is_trusted=False,
    )
    sqlite_session.add_all([account, untrusted_device])
    sqlite_session.flush()

    rule_txn = FraudRule(
        rule_code="TXN_HIGH_AMOUNT_DEVIATION",
        rule_name="High Amount Deviation",
        description="High amount rule",
        rule_category="TRANSACTION",
        default_risk_score=40,
        is_enabled=True,
        parameters={"multiplier": 3.0},
    )
    rule_ato = FraudRule(
        rule_code="ATO_NEW_DEVICE",
        rule_name="New Device Login",
        description="New device rule",
        rule_category="ACCOUNT_TAKEOVER",
        default_risk_score=35,
        is_enabled=True,
        parameters={"require_trusted": True},
    )
    sqlite_session.add_all([rule_txn, rule_ato])

    tx1 = Transaction(
        transaction_reference="TXN-P6-001",
        customer_id=customer.id,
        account_id=account.id,
        amount=Decimal("2500.00"),
        currency="AZN",
        merchant_name="Wire Transfer",
        merchant_category="TRANSFER",
        transaction_type="BANK_TRANSFER",
        transaction_channel="ONLINE",
        transaction_status="APPROVED",
        country_code="AZ",
        city="Baku",
        transaction_timestamp=NOW - timedelta(hours=3),
    )
    tx2 = Transaction(
        transaction_reference="TXN-P6-002",
        customer_id=customer.id,
        account_id=account.id,
        amount=Decimal("150.00"),
        currency="AZN",
        merchant_name="Online Store",
        merchant_category="RETAIL",
        transaction_type="ONLINE_PAYMENT",
        transaction_channel="WEB",
        transaction_status="DECLINED",
        country_code="AZ",
        city="Baku",
        transaction_timestamp=NOW - timedelta(hours=2),
    )
    sqlite_session.add_all([tx1, tx2])
    sqlite_session.flush()

    login_ok = LoginEvent(
        customer_id=customer.id,
        device_id=untrusted_device.id,
        ip_address="198.51.100.10",
        country_code="AZ",
        city="Baku",
        authentication_method="PASSWORD",
        authentication_status="SUCCESS",
        event_timestamp=NOW - timedelta(hours=2),
    )
    login_fail = LoginEvent(
        customer_id=customer.id,
        device_id=untrusted_device.id,
        ip_address="198.51.100.10",
        country_code="AZ",
        city="Baku",
        authentication_method="PASSWORD",
        authentication_status="FAILED",
        event_timestamp=NOW - timedelta(hours=2, minutes=5),
    )
    sec_evt = CustomerSecurityEvent(
        customer_id=customer.id,
        device_id=untrusted_device.id,
        ip_address="198.51.100.10",
        country_code="AZ",
        city="Baku",
        event_type="PASSWORD_CHANGE",
        event_timestamp=NOW - timedelta(hours=1, minutes=50),
    )
    sqlite_session.add_all([login_ok, login_fail, sec_evt])
    sqlite_session.flush()

    # Alert 1: resolved as FALSE_POSITIVE via case1 (acknowledged in 10m, resolved in 30m)
    alert1 = FraudAlert(
        customer_id=customer.id,
        dedup_key="dedup-p6-1",
        related_transaction_ids=[str(tx1.id)],
        related_rule_codes=["TXN_HIGH_AMOUNT_DEVIATION"],
        risk_score=65,
        risk_level="HIGH",
        priority="HIGH",
        status="RESOLVED",
        title="High Amount Alert",
        description="High amount detected",
        evidence={},
        acknowledged_by=analyst1.id,
        acknowledged_at=NOW - timedelta(minutes=50),
        resolved_by=analyst1.id,
        resolved_at=NOW - timedelta(minutes=30),
        created_at=NOW - timedelta(minutes=60),
    )
    # Alert 2: NEW unresolved alert with ATO rule (never counted as false positive)
    alert2 = FraudAlert(
        customer_id=customer.id,
        dedup_key="dedup-p6-2",
        related_transaction_ids=[],
        related_rule_codes=["ATO_NEW_DEVICE"],
        risk_score=85,
        risk_level="CRITICAL",
        priority="CRITICAL",
        status="NEW",
        title="Critical ATO Alert",
        description="New untrusted device login",
        evidence={},
        created_at=NOW - timedelta(minutes=20),
    )
    sqlite_session.add_all([alert1, alert2])
    sqlite_session.flush()

    case1 = FraudCase(
        case_reference="CASE-P6-001",
        customer_id=customer.id,
        primary_alert_id=alert1.id,
        assigned_analyst_id=analyst1.id,
        created_by=analyst1.id,
        title="Case 1 FP",
        description="Resolved FP",
        priority="HIGH",
        status="RESOLVED",
        resolution_outcome="FALSE_POSITIVE",
        resolution_explanation="Customer confirmed legitimate",
        resolved_by=analyst1.id,
        resolved_at=NOW - timedelta(minutes=20),
        created_at=NOW - timedelta(minutes=50),
    )
    case2 = FraudCase(
        case_reference="CASE-P6-002",
        customer_id=customer.id,
        primary_alert_id=alert2.id,
        assigned_analyst_id=analyst2.id,
        created_by=analyst2.id,
        title="Case 2 Open",
        description="Assigned to analyst2",
        priority="CRITICAL",
        status="OPEN",
        created_at=NOW - timedelta(minutes=15),
    )
    sqlite_session.add_all([case1, case2])
    sqlite_session.flush()

    sqlite_session.add_all(
        [
            CaseAlertLink(case_id=case1.id, alert_id=alert1.id),
            CaseAlertLink(case_id=case2.id, alert_id=alert2.id),
        ]
    )
    sqlite_session.commit()

    return {
        "admin": admin,
        "analyst1": analyst1,
        "analyst2": analyst2,
        "customer": customer,
        "alert1": alert1,
        "alert2": alert2,
        "case1": case1,
        "case2": case2,
    }


def _make_client(db: Session, user: User | None) -> TestClient:
    def _override_db() -> Generator[Session, None, None]:
        yield db

    app.dependency_overrides[get_db] = _override_db
    if user is not None:
        app.dependency_overrides[get_current_active_user] = lambda: user
    else:
        app.dependency_overrides.pop(get_current_active_user, None)
    return TestClient(app)


def test_phase6_analytics_and_operations_require_auth(sqlite_session: Session) -> None:
    client = _make_client(sqlite_session, None)
    try:
        for path in [
            "/api/v1/analytics/fraud",
            "/api/v1/analytics/ato",
            "/api/v1/analytics/risk",
            "/api/v1/analytics/false-positives",
            "/api/v1/analytics/rules",
            "/api/v1/operations/metrics",
        ]:
            assert client.get(path).status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_fraud_ato_risk_false_positive_and_rule_analytics(
    sqlite_session: Session, seeded_data: dict[str, object]
) -> None:
    admin = seeded_data["admin"]
    assert isinstance(admin, User)
    client = _make_client(sqlite_session, admin)
    try:
        fraud_resp = client.get("/api/v1/analytics/fraud")
        assert fraud_resp.status_code == 200
        fraud = fraud_resp.json()
        assert fraud["total_transactions"] == 2
        assert fraud["suspicious_transactions"] == 2  # tx1 in alert1 + tx2 DECLINED
        assert fraud["transaction_fraud_alerts"] == 1
        assert fraud["high_risk_transactions"] == 1

        ato_resp = client.get("/api/v1/analytics/ato")
        assert ato_resp.status_code == 200
        ato = ato_resp.json()
        assert ato["total_login_events"] == 2
        assert ato["failed_or_blocked_logins"] == 1
        assert ato["ato_alerts"] == 1
        assert ato["untrusted_device_logins"] == 2
        assert ato["password_change_events"] == 1

        risk_resp = client.get("/api/v1/analytics/risk")
        assert risk_resp.status_code == 200
        risk = risk_resp.json()
        level_map = {b["label"]: b["count"] for b in risk["alerts_by_risk_level"]}
        assert level_map["HIGH"] == 1
        assert level_map["CRITICAL"] == 1
        assert any(
            x["risk_level"] == "HIGH" and x["resolution_outcome"] == "FALSE_POSITIVE"
            for x in risk["risk_level_vs_case_outcome"]
        )

        fp_resp = client.get("/api/v1/analytics/false-positives")
        assert fp_resp.status_code == 200
        fp = fp_resp.json()
        assert fp["total_alerts"] == 2
        assert fp["resolved_false_positive_alerts"] == 1
        assert fp["false_positive_rate_percent"] == 50.0
        assert "FALSE_POSITIVE" in fp["formula_description"]
        by_rule = {r["rule_code"]: r for r in fp["by_rule"]}
        assert by_rule["TXN_HIGH_AMOUNT_DEVIATION"]["false_positive_count"] == 1
        assert by_rule["ATO_NEW_DEVICE"]["false_positive_count"] == 0

        rules_resp = client.get("/api/v1/analytics/rules")
        assert rules_resp.status_code == 200
        rules = {r["rule_code"]: r for r in rules_resp.json()["rules"]}
        assert rules["TXN_HIGH_AMOUNT_DEVIATION"]["alert_count"] == 1
        assert rules["TXN_HIGH_AMOUNT_DEVIATION"]["false_positive_count"] == 1
        assert rules["ATO_NEW_DEVICE"]["alert_count"] == 1
        assert rules["ATO_NEW_DEVICE"]["linked_case_count"] == 1
    finally:
        app.dependency_overrides.clear()


def test_operational_metrics_and_date_range_validation(
    sqlite_session: Session, seeded_data: dict[str, object]
) -> None:
    admin = seeded_data["admin"]
    analyst1 = seeded_data["analyst1"]
    assert isinstance(admin, User)
    assert isinstance(analyst1, User)

    client = _make_client(sqlite_session, admin)
    try:
        ops_resp = client.get("/api/v1/operations/metrics")
        assert ops_resp.status_code == 200
        ops = ops_resp.json()
        assert ops["average_alert_ack_minutes"] == pytest.approx(10.0, abs=0.5)
        assert ops["average_alert_resolve_minutes"] == pytest.approx(30.0, abs=0.5)
        assert ops["average_case_resolve_minutes"] == pytest.approx(30.0, abs=0.5)
        assert ops["open_and_unresolved_cases"] == 1
        assert ops["alert_backlog"] == 1
        assert len(ops["analyst_workload"]) == 2

        # Invalid date range -> 422
        bad_range = client.get(
            "/api/v1/analytics/fraud",
            params={
                "start_date": "2026-12-10T00:00:00Z",
                "end_date": "2026-12-01T00:00:00Z",
            },
        )
        assert bad_range.status_code == 422

        too_wide = client.get(
            "/api/v1/operations/metrics",
            params={
                "start_date": "2025-01-01T00:00:00Z",
                "end_date": "2026-12-06T00:00:00Z",
            },
        )
        assert too_wide.status_code == 422
    finally:
        app.dependency_overrides.clear()

    # Non-admin analyst1 sees only their own/unassigned cases in operational metrics
    client = _make_client(sqlite_session, analyst1)
    try:
        ops_analyst = client.get("/api/v1/operations/metrics").json()
        assert ops_analyst["open_and_unresolved_cases"] == 0
    finally:
        app.dependency_overrides.clear()
