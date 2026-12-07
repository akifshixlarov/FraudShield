"""Unit and SQLite-backed tests for Phase 3 AlertService lifecycle and deduplication."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

import app.models  # noqa: F401 - register all ORM models on Base.metadata
from app.alerts.service import (
    AlertNotFoundError,
    AlertService,
    InvalidAlertTransitionError,
)
from app.correlation.base import CorrelationPatternResult
from app.db.base import Base
from app.detection.base import RuleEvaluationResult
from app.models.customer import Customer
from app.models.risk_assessment import RiskAssessment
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
    """Bypass PostgreSQL Alembic migrations for isolated SQLite alert tests."""
    return None


@pytest.fixture()
def sqlite_db() -> Generator[Session, None, None]:
    """Provide an isolated in-memory SQLite session with all ORM tables created."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def _create_customer(db: Session, tag: str = "a") -> Customer:
    uid = uuid.uuid4().hex[:8]
    customer = Customer(
        customer_reference=f"CUST-ALT-{tag}-{uid}",
        first_name="Alert",
        last_name="Tester",
        email=f"alert-{tag}-{uid}@example.test",
        phone_number="+994501112233",
        customer_status="ACTIVE",
    )
    db.add(customer)
    db.flush()
    return customer


def _create_user(db: Session, role: UserRole = UserRole.ANALYST) -> User:
    uid = uuid.uuid4().hex[:8]
    user = User(
        username=f"user_{uid}",
        email=f"user_{uid}@example.test",
        password_hash="hashed_secret_not_used",
        role=role,
        is_active=True,
    )
    db.add(user)
    db.flush()
    return user


def _create_assessment(
    db: Session,
    customer: Customer,
    *,
    score: int,
    risk_level: str,
    rule_codes: list[str] | None = None,
) -> RiskAssessment:
    assessment = RiskAssessment(
        customer_id=customer.id,
        overall_score=score,
        risk_level=risk_level,
        contributing_rule_codes=rule_codes or [],
        rule_contributions=[],
        correlation_contribution=0,
        correlation_ids=[],
        explanation=f"Score {score} ({risk_level})",
        evaluated_at=NOW,
    )
    db.add(assessment)
    db.flush()
    return assessment


def _make_detection(
    customer_id: uuid.UUID,
    *,
    rule_code: str = "TXN_VELOCITY",
    tx_id: uuid.UUID | None = None,
) -> RuleEvaluationResult:
    return RuleEvaluationResult(
        rule_code=rule_code,
        rule_name=rule_code,
        rule_category="TRANSACTION",
        matched=True,
        customer_id=customer_id,
        related_transaction_id=tx_id,
        detection_timestamp=NOW,
        explanation="Matched",
    )


def _make_correlation(
    customer_id: uuid.UUID,
    *,
    matched: bool = True,
    pattern_code: str = "CORR_ATO_ACTIVITY",
    fingerprint: str | None = None,
) -> CorrelationPatternResult:
    return CorrelationPatternResult(
        pattern_code=pattern_code,
        pattern_name=pattern_code,
        matched=matched,
        customer_id=customer_id,
        correlation_fingerprint=fingerprint or uuid.uuid4().hex,
        window_minutes=120,
        explanation="Correlated",
        correlation_timestamp=NOW,
    )


def test_no_alert_when_low_and_no_correlation(sqlite_db: Session) -> None:
    customer = _create_customer(sqlite_db, "low")
    assessment = _create_assessment(sqlite_db, customer, score=29, risk_level="LOW")
    service = AlertService()

    alert, created = service.create_or_deduplicate_alert(
        sqlite_db,
        customer_id=customer.id,
        risk_assessment=assessment,
        correlation_records=[_make_correlation(customer.id, matched=False)],
        detection_results=[_make_detection(customer.id)],
    )

    assert alert is None
    assert created is False


def test_alert_created_when_low_with_matched_correlation(sqlite_db: Session) -> None:
    customer = _create_customer(sqlite_db, "low_corr")
    assessment = _create_assessment(sqlite_db, customer, score=20, risk_level="LOW")
    service = AlertService()

    alert, created = service.create_or_deduplicate_alert(
        sqlite_db,
        customer_id=customer.id,
        risk_assessment=assessment,
        correlation_records=[_make_correlation(customer.id, matched=True)],
        detection_results=[],
    )

    assert created is True
    assert alert is not None
    assert alert.status == "NEW"
    assert alert.risk_level == "LOW"
    assert alert.priority == "LOW"


@pytest.mark.parametrize(
    ("score", "risk_level"),
    [
        (30, "MEDIUM"),
        (65, "HIGH"),
        (85, "CRITICAL"),
    ],
)
def test_alert_created_and_priority_matches_risk_level(
    sqlite_db: Session, score: int, risk_level: str
) -> None:
    customer = _create_customer(sqlite_db, risk_level.lower())
    assessment = _create_assessment(
        sqlite_db,
        customer,
        score=score,
        risk_level=risk_level,
        rule_codes=["TXN_VELOCITY"],
    )
    service = AlertService()

    alert, created = service.create_or_deduplicate_alert(
        sqlite_db,
        customer_id=customer.id,
        risk_assessment=assessment,
        correlation_records=[],
        detection_results=[_make_detection(customer.id)],
    )

    assert created is True
    assert alert is not None
    assert alert.risk_score == score
    assert alert.risk_level == risk_level
    assert alert.priority == risk_level
    assert alert.status == "NEW"


def test_deduplication_within_window_and_new_alert_for_new_activity_or_after_resolution(
    sqlite_db: Session,
) -> None:
    customer = _create_customer(sqlite_db, "dedup")
    actor = _create_user(sqlite_db)
    tx1 = uuid.uuid4()
    tx2 = uuid.uuid4()
    assessment = _create_assessment(
        sqlite_db,
        customer,
        score=55,
        risk_level="MEDIUM",
        rule_codes=["TXN_VELOCITY"],
    )
    service = AlertService()

    # 1. First alert created
    alert1, created1 = service.create_or_deduplicate_alert(
        sqlite_db,
        customer_id=customer.id,
        risk_assessment=assessment,
        correlation_records=[],
        detection_results=[_make_detection(customer.id, tx_id=tx1)],
        dedup_window_minutes=60,
    )
    assert created1 is True
    assert alert1 is not None

    # 2. Same activity within dedup window -> deduplicated
    alert2, created2 = service.create_or_deduplicate_alert(
        sqlite_db,
        customer_id=customer.id,
        risk_assessment=assessment,
        correlation_records=[],
        detection_results=[_make_detection(customer.id, tx_id=tx1)],
        dedup_window_minutes=60,
    )
    assert created2 is False
    assert alert2 is not None
    assert alert2.id == alert1.id

    # 3. Genuinely new activity (different transaction) -> new alert created
    alert3, created3 = service.create_or_deduplicate_alert(
        sqlite_db,
        customer_id=customer.id,
        risk_assessment=assessment,
        correlation_records=[],
        detection_results=[_make_detection(customer.id, tx_id=tx2)],
        dedup_window_minutes=60,
    )
    assert created3 is True
    assert alert3 is not None
    assert alert3.id != alert1.id

    # 4. Resolve alert1, then same tx1 activity -> new alert allowed after resolution
    service.acknowledge_alert(sqlite_db, alert1.id, actor.id)
    service.resolve_alert(sqlite_db, alert1.id, actor.id, resolution_note="Confirmed false positive")

    alert4, created4 = service.create_or_deduplicate_alert(
        sqlite_db,
        customer_id=customer.id,
        risk_assessment=assessment,
        correlation_records=[],
        detection_results=[_make_detection(customer.id, tx_id=tx1)],
        dedup_window_minutes=60,
    )
    assert created4 is True
    assert alert4 is not None
    assert alert4.id != alert1.id


def test_alert_lifecycle_transitions_and_invalid_transitions(sqlite_db: Session) -> None:
    customer = _create_customer(sqlite_db, "lifecycle")
    analyst = _create_user(sqlite_db, UserRole.ANALYST)
    admin = _create_user(sqlite_db, UserRole.ADMIN)
    assessment = _create_assessment(
        sqlite_db, customer, score=75, risk_level="HIGH", rule_codes=["ATO_NEW_DEVICE"]
    )
    service = AlertService()

    alert, created = service.create_or_deduplicate_alert(
        sqlite_db,
        customer_id=customer.id,
        risk_assessment=assessment,
        correlation_records=[],
        detection_results=[_make_detection(customer.id, rule_code="ATO_NEW_DEVICE")],
    )
    assert created is True
    assert alert is not None

    # Invalid: NEW -> RESOLVED
    with pytest.raises(InvalidAlertTransitionError):
        service.resolve_alert(sqlite_db, alert.id, analyst.id, resolution_note="Skip ack")

    # Valid: NEW -> ACKNOWLEDGED
    ack = service.acknowledge_alert(sqlite_db, alert.id, analyst.id)
    assert ack.status == "ACKNOWLEDGED"
    assert ack.acknowledged_by == analyst.id
    assert ack.acknowledged_at is not None

    # Invalid: ACKNOWLEDGED -> ACKNOWLEDGED
    with pytest.raises(InvalidAlertTransitionError):
        service.acknowledge_alert(sqlite_db, alert.id, admin.id)

    # Valid: ACKNOWLEDGED -> RESOLVED
    res = service.resolve_alert(
        sqlite_db, alert.id, admin.id, resolution_note="Verified legitimate travel"
    )
    assert res.status == "RESOLVED"
    assert res.resolved_by == admin.id
    assert res.resolved_at is not None
    assert res.resolution_note == "Verified legitimate travel"

    # Invalid: RESOLVED -> ACKNOWLEDGED and RESOLVED -> RESOLVED
    with pytest.raises(InvalidAlertTransitionError):
        service.acknowledge_alert(sqlite_db, alert.id, analyst.id)
    with pytest.raises(InvalidAlertTransitionError):
        service.resolve_alert(sqlite_db, alert.id, admin.id)

    # Missing alert -> AlertNotFoundError
    with pytest.raises(AlertNotFoundError):
        service.get_alert(sqlite_db, uuid.uuid4())


def test_list_alerts_filtering_and_pagination(sqlite_db: Session) -> None:
    cust1 = _create_customer(sqlite_db, "list1")
    cust2 = _create_customer(sqlite_db, "list2")
    actor = _create_user(sqlite_db)
    service = AlertService()

    a1, _ = service.create_or_deduplicate_alert(
        sqlite_db,
        customer_id=cust1.id,
        risk_assessment=_create_assessment(sqlite_db, cust1, score=45, risk_level="MEDIUM"),
        correlation_records=[],
        detection_results=[_make_detection(cust1.id, tx_id=uuid.uuid4())],
    )
    a2, _ = service.create_or_deduplicate_alert(
        sqlite_db,
        customer_id=cust1.id,
        risk_assessment=_create_assessment(sqlite_db, cust1, score=85, risk_level="CRITICAL"),
        correlation_records=[],
        detection_results=[_make_detection(cust1.id, tx_id=uuid.uuid4())],
    )
    a3, _ = service.create_or_deduplicate_alert(
        sqlite_db,
        customer_id=cust2.id,
        risk_assessment=_create_assessment(sqlite_db, cust2, score=65, risk_level="HIGH"),
        correlation_records=[],
        detection_results=[_make_detection(cust2.id, tx_id=uuid.uuid4())],
    )
    assert a1 is not None and a2 is not None and a3 is not None
    service.acknowledge_alert(sqlite_db, a2.id, actor.id)

    rows_cust1, total_cust1 = service.list_alerts(sqlite_db, customer_id=cust1.id)
    assert total_cust1 == 2
    assert len(rows_cust1) == 2

    rows_ack, total_ack = service.list_alerts(sqlite_db, status="ACKNOWLEDGED", risk_level="CRITICAL")
    assert total_ack == 1
    assert rows_ack[0].id == a2.id

    page, total_all = service.list_alerts(
        sqlite_db,
        start_date=NOW - timedelta(days=1),
        end_date=NOW + timedelta(days=1),
        limit=2,
        offset=1,
    )
    assert total_all == 3
    assert len(page) == 2
