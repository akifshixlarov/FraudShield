"""Unit and SQLite-backed tests for Phase 3 EventCorrelationEngine and correlation patterns."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

import app.models  # noqa: F401 - register all ORM models on Base.metadata
from app.correlation.engine import EventCorrelationEngine
from app.correlation.patterns import (
    AccountTakeoverActivityPattern,
    SuspiciousLoginToTransferPattern,
    TransactionFraudPattern,
)
from app.db.base import Base
from app.detection.base import RuleEvaluationResult
from app.models.account import Account
from app.models.beneficiary import Beneficiary
from app.models.correlation_result import CorrelationResult
from app.models.customer import Customer
from app.models.device import Device
from app.models.login_event import LoginEvent
from app.models.security_event import CustomerSecurityEvent
from app.models.transaction import Transaction

BASE_TS = datetime(2026, 12, 6, 12, 0, 0, tzinfo=timezone.utc)


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw) -> str:
    return "JSON"


@compiles(UUID, "sqlite")
def _compile_uuid_sqlite(type_, compiler, **kw) -> str:
    return "CHAR(36)"


@pytest.fixture(scope="session", autouse=True)
def apply_test_migrations() -> None:
    """Bypass PostgreSQL Alembic migrations for isolated SQLite correlation tests."""
    return None


@pytest.fixture()
def sqlite_db() -> Generator[Session, None, None]:
    """Provide an isolated in-memory SQLite session with all ORM tables created."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def _create_customer_and_account(db: Session, tag: str) -> tuple[Customer, Account]:
    uid = uuid.uuid4().hex[:8]
    customer = Customer(
        customer_reference=f"CUST-CORR-{tag}-{uid}",
        first_name="Test",
        last_name="User",
        email=f"corr-{tag}-{uid}@example.test",
        phone_number="+994501112233",
        customer_status="ACTIVE",
    )
    db.add(customer)
    db.flush()

    account = Account(
        customer_id=customer.id,
        account_reference=f"ACC-CORR-{tag}-{uid}",
        account_type="CHECKING",
        currency="USD",
        account_status="ACTIVE",
    )
    db.add(account)
    db.flush()
    return customer, account


def _create_device(
    db: Session,
    customer: Customer,
    *,
    is_trusted: bool = False,
    seen_at: datetime = BASE_TS,
) -> Device:
    device = Device(
        customer_id=customer.id,
        device_reference=f"DEV-{uuid.uuid4().hex[:12]}",
        device_type="DESKTOP",
        operating_system="Windows 11",
        browser="Chrome",
        first_seen_at=seen_at,
        last_seen_at=seen_at,
        is_trusted=is_trusted,
    )
    db.add(device)
    db.flush()
    return device


def _create_login(
    db: Session,
    customer: Customer,
    *,
    device_id: uuid.UUID | None = None,
    status: str = "SUCCESS",
    timestamp: datetime = BASE_TS,
) -> LoginEvent:
    ev = LoginEvent(
        customer_id=customer.id,
        device_id=device_id,
        ip_address="203.0.113.10",
        country_code="GB",
        city="London",
        authentication_method="PASSWORD",
        authentication_status=status,
        event_timestamp=timestamp,
        created_at=timestamp,
    )
    db.add(ev)
    db.flush()
    return ev


def _create_beneficiary(
    db: Session,
    customer: Customer,
    *,
    created_at: datetime = BASE_TS,
) -> Beneficiary:
    ben = Beneficiary(
        customer_id=customer.id,
        beneficiary_reference=f"BEN-{uuid.uuid4().hex[:10]}",
        beneficiary_name="External Recipient",
        bank_name="Test Bank",
        country_code="DE",
        is_active=True,
        created_at=created_at,
    )
    db.add(ben)
    db.flush()
    return ben


def _create_transaction(
    db: Session,
    customer: Customer,
    account: Account,
    *,
    amount: float,
    timestamp: datetime,
    transaction_type: str = "BANK_TRANSFER",
    beneficiary_id: uuid.UUID | None = None,
) -> Transaction:
    tx = Transaction(
        transaction_reference=f"TX-{uuid.uuid4().hex[:16]}",
        customer_id=customer.id,
        account_id=account.id,
        beneficiary_id=beneficiary_id,
        amount=Decimal(f"{amount:.2f}"),
        currency="USD",
        merchant_name="Wire Transfer",
        merchant_category="TRANSFERS",
        transaction_type=transaction_type,
        transaction_channel="WEB",
        transaction_status="APPROVED",
        country_code="DE",
        city="Berlin",
        transaction_timestamp=timestamp,
        created_at=timestamp,
    )
    db.add(tx)
    db.flush()
    return tx


def _create_security_event(
    db: Session,
    customer: Customer,
    *,
    device_id: uuid.UUID | None = None,
    event_type: str = "PASSWORD_CHANGE",
    timestamp: datetime = BASE_TS,
) -> CustomerSecurityEvent:
    sec = CustomerSecurityEvent(
        customer_id=customer.id,
        device_id=device_id,
        ip_address="203.0.113.10",
        country_code="GB",
        city="London",
        event_type=event_type,
        event_timestamp=timestamp,
        created_at=timestamp,
    )
    db.add(sec)
    db.flush()
    return sec


def _make_signal(
    customer_id: uuid.UUID,
    *,
    rule_code: str,
    rule_category: str,
    tx_id: uuid.UUID | None = None,
    login_id: uuid.UUID | None = None,
    timestamp: datetime = BASE_TS,
) -> RuleEvaluationResult:
    return RuleEvaluationResult(
        rule_code=rule_code,
        rule_name=rule_code,
        rule_category=rule_category,  # type: ignore[arg-type]
        matched=True,
        customer_id=customer_id,
        related_transaction_id=tx_id,
        related_login_event_id=login_id,
        detection_timestamp=timestamp,
        explanation=f"{rule_code} matched",
    )


def test_login_to_transfer_pattern_matches_and_outside_window_does_not(
    sqlite_db: Session,
) -> None:
    customer, account = _create_customer_and_account(sqlite_db, "l2t")
    untrusted_dev = _create_device(sqlite_db, customer, is_trusted=False, seen_at=BASE_TS)
    login = _create_login(
        sqlite_db, customer, device_id=untrusted_dev.id, status="SUCCESS", timestamp=BASE_TS
    )
    ben = _create_beneficiary(sqlite_db, customer, created_at=BASE_TS + timedelta(minutes=15))
    tx = _create_transaction(
        sqlite_db,
        customer,
        account,
        amount=2500.00,
        timestamp=BASE_TS + timedelta(minutes=30),
        beneficiary_id=ben.id,
    )

    signals = [
        _make_signal(
            customer.id,
            rule_code="ATO_NEW_DEVICE",
            rule_category="ACCOUNT_TAKEOVER",
            login_id=login.id,
            timestamp=BASE_TS,
        ),
        _make_signal(
            customer.id,
            rule_code="TXN_NEW_BENEFICIARY",
            rule_category="TRANSACTION",
            tx_id=tx.id,
            timestamp=BASE_TS + timedelta(minutes=30),
        ),
    ]

    pattern = SuspiciousLoginToTransferPattern()
    matched = pattern.evaluate(
        sqlite_db,
        customer_id=customer.id,
        detection_results=signals,
        window_minutes=60,
    )
    assert matched.matched is True
    assert matched.pattern_code == "CORR_SUSPICIOUS_LOGIN_TO_TRANSFER"
    assert login.id in matched.source_login_event_ids
    assert ben.id in matched.source_beneficiary_ids
    assert tx.id in matched.source_transaction_ids
    assert "ATO_NEW_DEVICE" in matched.matched_rule_codes

    # Window too narrow (10 min < 30 min transfer) -> outside window -> does not match
    outside = pattern.evaluate(
        sqlite_db,
        customer_id=customer.id,
        detection_results=signals,
        window_minutes=10,
    )
    assert outside.matched is False


def test_transaction_fraud_pattern_matches_and_respects_window(sqlite_db: Session) -> None:
    customer, account = _create_customer_and_account(sqlite_db, "txn")
    tx1 = _create_transaction(sqlite_db, customer, account, amount=1200.00, timestamp=BASE_TS)
    tx2 = _create_transaction(
        sqlite_db,
        customer,
        account,
        amount=1800.00,
        timestamp=BASE_TS + timedelta(minutes=25),
    )

    signals = [
        _make_signal(
            customer.id,
            rule_code="TXN_VELOCITY",
            rule_category="TRANSACTION",
            tx_id=tx1.id,
            timestamp=BASE_TS,
        ),
        _make_signal(
            customer.id,
            rule_code="TXN_HIGH_AMOUNT_DEVIATION",
            rule_category="TRANSACTION",
            tx_id=tx2.id,
            timestamp=BASE_TS + timedelta(minutes=25),
        ),
    ]

    pattern = TransactionFraudPattern()
    matched = pattern.evaluate(
        sqlite_db,
        customer_id=customer.id,
        detection_results=signals,
        window_minutes=60,
    )
    assert matched.matched is True
    assert matched.pattern_code == "CORR_TRANSACTION_FRAUD_PATTERN"
    assert set(matched.matched_rule_codes) == {"TXN_HIGH_AMOUNT_DEVIATION", "TXN_VELOCITY"}
    assert set(matched.source_transaction_ids) == {tx1.id, tx2.id}

    # Outside window (15 min < 25 min apart)
    outside = pattern.evaluate(
        sqlite_db,
        customer_id=customer.id,
        detection_results=signals,
        window_minutes=15,
    )
    assert outside.matched is False

    # Same rule_code twice is NOT 2 distinct signals
    same_rule = pattern.evaluate(
        sqlite_db,
        customer_id=customer.id,
        detection_results=[
            signals[0],
            _make_signal(
                customer.id,
                rule_code="TXN_VELOCITY",
                rule_category="TRANSACTION",
                tx_id=tx2.id,
                timestamp=BASE_TS + timedelta(minutes=25),
            ),
        ],
        window_minutes=60,
    )
    assert same_rule.matched is False


def test_ato_activity_pattern_matches_and_respects_window(sqlite_db: Session) -> None:
    customer, _ = _create_customer_and_account(sqlite_db, "ato")
    unfamiliar_dev = _create_device(sqlite_db, customer, is_trusted=False, seen_at=BASE_TS)
    failed_login = _create_login(
        sqlite_db, customer, device_id=unfamiliar_dev.id, status="FAILED", timestamp=BASE_TS
    )
    success_login = _create_login(
        sqlite_db,
        customer,
        device_id=unfamiliar_dev.id,
        status="SUCCESS",
        timestamp=BASE_TS + timedelta(minutes=5),
    )
    sec_event = _create_security_event(
        sqlite_db,
        customer,
        device_id=unfamiliar_dev.id,
        event_type="PASSWORD_CHANGE",
        timestamp=BASE_TS + timedelta(minutes=10),
    )
    ben = _create_beneficiary(sqlite_db, customer, created_at=BASE_TS + timedelta(minutes=8))

    signals = [
        _make_signal(
            customer.id,
            rule_code="ATO_FAILED_LOGIN_BURST",
            rule_category="ACCOUNT_TAKEOVER",
            login_id=failed_login.id,
            timestamp=BASE_TS,
        ),
        _make_signal(
            customer.id,
            rule_code="ATO_NEW_DEVICE",
            rule_category="ACCOUNT_TAKEOVER",
            login_id=success_login.id,
            timestamp=BASE_TS + timedelta(minutes=5),
        ),
    ]

    pattern = AccountTakeoverActivityPattern()
    matched = pattern.evaluate(
        sqlite_db,
        customer_id=customer.id,
        detection_results=signals,
        window_minutes=60,
    )
    assert matched.matched is True
    assert matched.pattern_code == "CORR_ATO_ACTIVITY"
    assert failed_login.id in matched.source_login_event_ids
    assert success_login.id in matched.source_login_event_ids
    assert sec_event.id in matched.source_security_event_ids
    assert ben.id in matched.source_beneficiary_ids

    # Outside window (2 minutes) -> indicators at t=0, t=5, t=10 are all >2 min apart
    outside = pattern.evaluate(
        sqlite_db,
        customer_id=customer.id,
        detection_results=signals,
        window_minutes=2,
    )
    assert outside.matched is False


def test_cross_customer_isolation_never_correlates_other_customers(sqlite_db: Session) -> None:
    cust_a, acc_a = _create_customer_and_account(sqlite_db, "isoA")
    cust_b, acc_b = _create_customer_and_account(sqlite_db, "isoB")

    # Customer B has full suspicious login -> beneficiary -> transfer + 2 TXN signals + ATO signals
    dev_b = _create_device(sqlite_db, cust_b, is_trusted=False, seen_at=BASE_TS)
    login_b = _create_login(sqlite_db, cust_b, device_id=dev_b.id, status="SUCCESS", timestamp=BASE_TS)
    ben_b = _create_beneficiary(sqlite_db, cust_b, created_at=BASE_TS + timedelta(minutes=5))
    tx_b = _create_transaction(
        sqlite_db,
        cust_b,
        acc_b,
        amount=5000.00,
        timestamp=BASE_TS + timedelta(minutes=10),
        beneficiary_id=ben_b.id,
    )
    _create_security_event(sqlite_db, cust_b, device_id=dev_b.id, timestamp=BASE_TS + timedelta(minutes=7))

    # Customer A only has 1 harmless transaction and 1 signal
    tx_a = _create_transaction(sqlite_db, cust_a, acc_a, amount=50.00, timestamp=BASE_TS)

    mixed_signals = [
        _make_signal(
            cust_b.id,
            rule_code="ATO_NEW_DEVICE",
            rule_category="ACCOUNT_TAKEOVER",
            login_id=login_b.id,
            timestamp=BASE_TS,
        ),
        _make_signal(
            cust_b.id,
            rule_code="TXN_VELOCITY",
            rule_category="TRANSACTION",
            tx_id=tx_b.id,
            timestamp=BASE_TS + timedelta(minutes=10),
        ),
        _make_signal(
            cust_b.id,
            rule_code="TXN_HIGH_AMOUNT_DEVIATION",
            rule_category="TRANSACTION",
            tx_id=tx_b.id,
            timestamp=BASE_TS + timedelta(minutes=10),
        ),
        _make_signal(
            cust_a.id,
            rule_code="TXN_VELOCITY",
            rule_category="TRANSACTION",
            tx_id=tx_a.id,
            timestamp=BASE_TS,
        ),
    ]

    engine = EventCorrelationEngine()
    results_a = engine.evaluate_customer(
        sqlite_db,
        customer_id=cust_a.id,
        detection_results=mixed_signals,
        persist=False,
    )

    assert all(res.customer_id == cust_a.id for res in results_a)
    assert all(res.matched is False for res in results_a)


def test_correlation_fingerprint_idempotency_prevents_duplicates(sqlite_db: Session) -> None:
    customer, account = _create_customer_and_account(sqlite_db, "dedup")
    tx1 = _create_transaction(sqlite_db, customer, account, amount=1500.00, timestamp=BASE_TS)
    tx2 = _create_transaction(
        sqlite_db, customer, account, amount=2000.00, timestamp=BASE_TS + timedelta(minutes=5)
    )
    signals = [
        _make_signal(
            customer.id,
            rule_code="TXN_VELOCITY",
            rule_category="TRANSACTION",
            tx_id=tx1.id,
            timestamp=BASE_TS,
        ),
        _make_signal(
            customer.id,
            rule_code="TXN_GEO_ANOMALY",
            rule_category="TRANSACTION",
            tx_id=tx2.id,
            timestamp=BASE_TS + timedelta(minutes=5),
        ),
    ]

    engine = EventCorrelationEngine()
    first = engine.evaluate_customer(
        sqlite_db, customer_id=customer.id, detection_results=signals, persist=True
    )
    second = engine.evaluate_customer(
        sqlite_db, customer_id=customer.id, detection_results=signals, persist=True
    )

    assert any(r.matched for r in first)
    assert any(r.matched for r in second)

    persisted_rows = list(
        sqlite_db.scalars(
            select(CorrelationResult).where(CorrelationResult.customer_id == customer.id)
        ).all()
    )
    assert len(persisted_rows) == 1


def test_insufficient_or_missing_event_history_returns_unmatched(sqlite_db: Session) -> None:
    customer, _ = _create_customer_and_account(sqlite_db, "empty")
    engine = EventCorrelationEngine()

    results = engine.evaluate_customer(
        sqlite_db,
        customer_id=customer.id,
        detection_results=[],
        persist=True,
    )

    assert len(results) == 3
    assert all(r.matched is False for r in results)
    assert sqlite_db.scalars(select(CorrelationResult)).all() == []
