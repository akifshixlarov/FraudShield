"""Unit and integration tests for Phase 2 Transaction Fraud Detection rules & engine."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app.detection.base import InvalidRuleConfigError, RuleEvaluationResult
from app.detection.transaction.engine import TransactionDetectionEngine
from app.detection.transaction.rules import (
    ALL_TRANSACTION_RULES,
    CardTestingRule,
    GeoAnomalyRule,
    HighAmountDeviationRule,
    NewBeneficiaryRule,
    RepeatedDeclinesRule,
    UnusualMerchantActivityRule,
    VelocityRule,
)
from app.models.account import Account
from app.models.beneficiary import Beneficiary
from app.models.customer import Customer
from app.models.fraud_rule import FraudRule
from app.models.transaction import Transaction

pytestmark = pytest.mark.usefixtures("seeded_module")

BASE_TS = datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone.utc)


def _create_customer_and_account(db: Session, tag: str) -> tuple[Customer, Account]:
    uid = uuid.uuid4().hex[:8]
    customer = Customer(
        customer_reference=f"CUST-TXN-{tag}-{uid}",
        first_name="Test",
        last_name="Customer",
        email=f"txn-{tag}-{uid}@example.test",
        phone_number="+994501112233",
        customer_status="ACTIVE",
    )
    db.add(customer)
    db.flush()

    account = Account(
        customer_id=customer.id,
        account_reference=f"ACC-TXN-{tag}-{uid}",
        account_type="CHECKING",
        currency="USD",
        account_status="ACTIVE",
    )
    db.add(account)
    db.flush()
    return customer, account


def _create_transaction(
    db: Session,
    customer: Customer,
    account: Account,
    *,
    amount: float,
    timestamp: datetime,
    merchant_name: str = "Baku Fresh Mart",
    merchant_category: str = "GROCERIES",
    transaction_type: str = "CARD_PAYMENT",
    transaction_channel: str = "POS",
    transaction_status: str = "APPROVED",
    country_code: str = "AZ",
    city: str = "Baku",
    beneficiary_id: uuid.UUID | None = None,
) -> Transaction:
    tx = Transaction(
        transaction_reference=f"TX-{uuid.uuid4().hex[:16]}",
        customer_id=customer.id,
        account_id=account.id,
        beneficiary_id=beneficiary_id,
        amount=Decimal(f"{amount:.2f}"),
        currency="USD",
        merchant_name=merchant_name,
        merchant_category=merchant_category,
        transaction_type=transaction_type,
        transaction_channel=transaction_channel,
        transaction_status=transaction_status,
        country_code=country_code,
        city=city,
        transaction_timestamp=timestamp,
        created_at=timestamp,
    )
    db.add(tx)
    db.flush()
    return tx


def _set_rule_state(
    db: Session,
    rule_code: str,
    *,
    is_enabled: bool = True,
    parameters: dict | None = None,
) -> FraudRule:
    rule = db.query(FraudRule).filter(FraudRule.rule_code == rule_code).one()
    rule.is_enabled = is_enabled
    if parameters is not None:
        rule.parameters = parameters
    db.flush()
    return rule


# ---------------------------------------------------------------------------
# 1. TXN_HIGH_AMOUNT_DEVIATION
# ---------------------------------------------------------------------------


def test_high_amount_deviation_suspicious_and_normal(db_session: Session) -> None:
    rule = HighAmountDeviationRule()
    params = rule.resolve_parameters(None)
    customer, account = _create_customer_and_account(db_session, "had1")

    for i in range(3):
        _create_transaction(
            db_session,
            customer,
            account,
            amount=100.0,
            timestamp=BASE_TS - timedelta(days=i + 1),
        )

    suspicious = _create_transaction(db_session, customer, account, amount=350.0, timestamp=BASE_TS)
    cust_n, acc_n = _create_customer_and_account(db_session, "had_norm")
    for i in range(3):
        _create_transaction(
            db_session, cust_n, acc_n, amount=100.0, timestamp=BASE_TS - timedelta(days=i + 1)
        )
    normal = _create_transaction(
        db_session, cust_n, acc_n, amount=200.0, timestamp=BASE_TS
    )

    res_match = rule.evaluate(
        db_session, customer_id=customer.id, parameters=params, transaction_id=suspicious.id
    )
    assert res_match.matched is True
    assert res_match.evidence["used_fallback_threshold"] is False
    assert res_match.evidence["baseline_avg"] == 100.0

    res_normal = rule.evaluate(
        db_session, customer_id=cust_n.id, parameters=params, transaction_id=normal.id
    )
    assert res_normal.matched is False


def test_high_amount_deviation_insufficient_history_and_boundary(db_session: Session) -> None:
    rule = HighAmountDeviationRule()
    params = rule.resolve_parameters(None)

    # Insufficient history (< 3 prior txns): uses fallback_threshold=5000.0 (>=)
    cust_fb, acc_fb = _create_customer_and_account(db_session, "had_fb")
    _create_transaction(
        db_session, cust_fb, acc_fb, amount=100.0, timestamp=BASE_TS - timedelta(days=1)
    )
    below_fb = _create_transaction(
        db_session, cust_fb, acc_fb, amount=4999.99, timestamp=BASE_TS - timedelta(minutes=1)
    )
    at_fb = _create_transaction(db_session, cust_fb, acc_fb, amount=5000.0, timestamp=BASE_TS)

    res_below_fb = rule.evaluate(
        db_session, customer_id=cust_fb.id, parameters=params, transaction_id=below_fb.id
    )
    assert res_below_fb.matched is False
    assert res_below_fb.evidence["used_fallback_threshold"] is True

    res_at_fb = rule.evaluate(
        db_session, customer_id=cust_fb.id, parameters=params, transaction_id=at_fb.id
    )
    assert res_at_fb.matched is True
    assert res_at_fb.evidence["used_fallback_threshold"] is True

    # Baseline boundary: avg=100, multiplier=3.0 => strict > 300.0
    cust_b, acc_b = _create_customer_and_account(db_session, "had_b")
    for i in range(3):
        _create_transaction(
            db_session, cust_b, acc_b, amount=100.0, timestamp=BASE_TS - timedelta(days=i + 1)
        )
    exact_limit = _create_transaction(
        db_session, cust_b, acc_b, amount=300.0, timestamp=BASE_TS - timedelta(minutes=2)
    )
    cust_b2, acc_b2 = _create_customer_and_account(db_session, "had_b2")
    for i in range(3):
        _create_transaction(
            db_session, cust_b2, acc_b2, amount=100.0, timestamp=BASE_TS - timedelta(days=i + 1)
        )
    over_limit = _create_transaction(db_session, cust_b2, acc_b2, amount=300.01, timestamp=BASE_TS)

    assert (
        rule.evaluate(
            db_session, customer_id=cust_b.id, parameters=params, transaction_id=exact_limit.id
        ).matched
        is False
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust_b2.id, parameters=params, transaction_id=over_limit.id
        ).matched
        is True
    )


def test_high_amount_deviation_disabled_and_invalid_config(db_session: Session) -> None:
    rule = HighAmountDeviationRule()
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"multiplier": 0})
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"unknown_param": 123})

    customer, account = _create_customer_and_account(db_session, "had_dis")
    tx = _create_transaction(db_session, customer, account, amount=9999.0, timestamp=BASE_TS)
    _set_rule_state(db_session, "TXN_HIGH_AMOUNT_DEVIATION", is_enabled=False)

    engine = TransactionDetectionEngine()
    res = engine.evaluate_transaction(
        db_session, transaction_id=tx.id, rule_codes=["TXN_HIGH_AMOUNT_DEVIATION"]
    )[0]
    assert res.matched is False
    assert res.evidence["rule_enabled"] is False


# ---------------------------------------------------------------------------
# 2. TXN_VELOCITY
# ---------------------------------------------------------------------------


def test_velocity_suspicious_normal_insufficient_and_boundary(db_session: Session) -> None:
    rule = VelocityRule()
    params = rule.resolve_parameters(None)  # window_minutes=10, max_transactions=5

    # Insufficient history (1 tx)
    cust_ins, acc_ins = _create_customer_and_account(db_session, "vel_ins")
    single = _create_transaction(db_session, cust_ins, acc_ins, amount=25.0, timestamp=BASE_TS)
    res_ins = rule.evaluate(
        db_session, customer_id=cust_ins.id, parameters=params, transaction_id=single.id
    )
    assert res_ins.matched is False
    assert res_ins.evidence["transaction_count"] == 1

    # Boundary (exactly 5 txns in 10m -> False) vs Suspicious (6 txns in 10m -> True)
    cust, acc = _create_customer_and_account(db_session, "vel")
    # Outside window (10m 1s before txns[-1]): should not count
    _create_transaction(
        db_session, cust, acc, amount=10.0, timestamp=BASE_TS - timedelta(minutes=16, seconds=1)
    )
    txns = [
        _create_transaction(
            db_session, cust, acc, amount=10.0, timestamp=BASE_TS - timedelta(minutes=10 - i)
        )
        for i in range(5)
    ]
    res_at_5 = rule.evaluate(
        db_session, customer_id=cust.id, parameters=params, transaction_id=txns[-1].id
    )
    assert res_at_5.matched is False
    assert res_at_5.evidence["transaction_count"] == 5

    sixth = _create_transaction(db_session, cust, acc, amount=10.0, timestamp=BASE_TS)
    res_at_6 = rule.evaluate(
        db_session, customer_id=cust.id, parameters=params, transaction_id=sixth.id
    )
    assert res_at_6.matched is True
    assert res_at_6.evidence["transaction_count"] == 6


def test_velocity_disabled_and_invalid_config(db_session: Session) -> None:
    rule = VelocityRule()
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"window_minutes": -5})
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"bad_key": 1})

    cust, acc = _create_customer_and_account(db_session, "vel_dis")
    tx = None
    for i in range(6):
        tx = _create_transaction(
            db_session, cust, acc, amount=10.0, timestamp=BASE_TS - timedelta(seconds=i * 10)
        )
    assert tx is not None
    _set_rule_state(db_session, "TXN_VELOCITY", is_enabled=False)

    engine = TransactionDetectionEngine()
    res = engine.evaluate_transaction(
        db_session, transaction_id=tx.id, rule_codes=["TXN_VELOCITY"]
    )[0]
    assert res.matched is False
    assert res.evidence["rule_enabled"] is False


# ---------------------------------------------------------------------------
# 3. TXN_CARD_TESTING
# ---------------------------------------------------------------------------


def test_card_testing_suspicious_normal_insufficient_and_boundary(db_session: Session) -> None:
    rule = CardTestingRule()
    params = rule.resolve_parameters(
        None
    )  # window=15, max_small_amount=15.0, min_attempts=3, min_distinct_merchants=2

    # Insufficient history (only 2 small txns)
    cust_ins, acc_ins = _create_customer_and_account(db_session, "ct_ins")
    _create_transaction(
        db_session, cust_ins, acc_ins, amount=5.0, timestamp=BASE_TS - timedelta(minutes=2),
        merchant_name="Merchant A",
    )
    t2 = _create_transaction(
        db_session, cust_ins, acc_ins, amount=5.0, timestamp=BASE_TS,
        merchant_name="Merchant B",
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust_ins.id, parameters=params, transaction_id=t2.id
        ).matched
        is False
    )

    # Normal: 3 small txns at same merchant (distinct_merchants=1 < 2)
    cust_norm, acc_norm = _create_customer_and_account(db_session, "ct_norm")
    for i in range(3):
        tn = _create_transaction(
            db_session, cust_norm, acc_norm, amount=5.0, timestamp=BASE_TS - timedelta(minutes=3 - i),
            merchant_name="Same Merchant",
        )
    assert (
        rule.evaluate(
            db_session, customer_id=cust_norm.id, parameters=params, transaction_id=tn.id
        ).matched
        is False
    )

    # Boundary & Suspicious: 3 attempts, 2 merchants, amount == 15.0 -> True; 15.01 -> False
    cust_b, acc_b = _create_customer_and_account(db_session, "ct_b")
    _create_transaction(
        db_session, cust_b, acc_b, amount=2.0, timestamp=BASE_TS - timedelta(minutes=5),
        merchant_name="Merchant A", transaction_status="DECLINED",
    )
    _create_transaction(
        db_session, cust_b, acc_b, amount=3.0, timestamp=BASE_TS - timedelta(minutes=3),
        merchant_name="Merchant B", transaction_status="DECLINED",
    )
    at_boundary = _create_transaction(
        db_session, cust_b, acc_b, amount=15.0, timestamp=BASE_TS - timedelta(minutes=1),
        merchant_name="Merchant A",
    )
    over_boundary = _create_transaction(
        db_session, cust_b, acc_b, amount=15.01, timestamp=BASE_TS,
        merchant_name="Merchant B",
    )
    res_at = rule.evaluate(
        db_session, customer_id=cust_b.id, parameters=params, transaction_id=at_boundary.id
    )
    assert res_at.matched is True
    assert res_at.evidence["attempt_count"] == 3
    assert res_at.evidence["distinct_merchant_count"] == 2

    assert (
        rule.evaluate(
            db_session, customer_id=cust_b.id, parameters=params, transaction_id=over_boundary.id
        ).matched
        is False
    )


def test_card_testing_disabled_and_invalid_config(db_session: Session) -> None:
    rule = CardTestingRule()
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"max_small_amount": 0})
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"extra": True})

    cust, acc = _create_customer_and_account(db_session, "ct_dis")
    _create_transaction(
        db_session, cust, acc, amount=2.0, timestamp=BASE_TS - timedelta(minutes=2), merchant_name="M1"
    )
    _create_transaction(
        db_session, cust, acc, amount=2.0, timestamp=BASE_TS - timedelta(minutes=1), merchant_name="M2"
    )
    tx = _create_transaction(
        db_session, cust, acc, amount=2.0, timestamp=BASE_TS, merchant_name="M1"
    )
    _set_rule_state(db_session, "TXN_CARD_TESTING", is_enabled=False)

    res = TransactionDetectionEngine().evaluate_transaction(
        db_session, transaction_id=tx.id, rule_codes=["TXN_CARD_TESTING"]
    )[0]
    assert res.matched is False
    assert res.evidence["rule_enabled"] is False


# ---------------------------------------------------------------------------
# 4. TXN_NEW_BENEFICIARY
# ---------------------------------------------------------------------------


def test_new_beneficiary_suspicious_normal_insufficient_and_boundary(db_session: Session) -> None:
    rule = NewBeneficiaryRule()
    params = rule.resolve_parameters(None)  # new_beneficiary_hours=24, min_amount=500.0
    cust, acc = _create_customer_and_account(db_session, "nb")

    # No beneficiary (insufficient context)
    no_ben_tx = _create_transaction(db_session, cust, acc, amount=1000.0, timestamp=BASE_TS)
    res_no_ben = rule.evaluate(
        db_session, customer_id=cust.id, parameters=params, transaction_id=no_ben_tx.id
    )
    assert res_no_ben.matched is False
    assert res_no_ben.evidence["has_beneficiary"] is False

    # Old beneficiary (normal)
    old_ben = Beneficiary(
        customer_id=cust.id,
        beneficiary_reference=f"BEN-OLD-{uuid.uuid4().hex[:8]}",
        beneficiary_name="Old Partner",
        bank_name="Demo Bank",
        country_code="AZ",
        created_at=BASE_TS - timedelta(hours=48),
    )
    db_session.add(old_ben)
    db_session.flush()
    normal_tx = _create_transaction(
        db_session, cust, acc, amount=800.0, timestamp=BASE_TS,
        transaction_type="BANK_TRANSFER", beneficiary_id=old_ben.id,
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust.id, parameters=params, transaction_id=normal_tx.id
        ).matched
        is False
    )

    # Boundary: exactly 24h old and amount == 500.0 -> True; 499.99 -> False
    new_ben = Beneficiary(
        customer_id=cust.id,
        beneficiary_reference=f"BEN-NEW-{uuid.uuid4().hex[:8]}",
        beneficiary_name="Fresh Beneficiary",
        bank_name="Demo Bank",
        country_code="TR",
        created_at=BASE_TS - timedelta(hours=24),
    )
    db_session.add(new_ben)
    db_session.flush()

    at_boundary = _create_transaction(
        db_session, cust, acc, amount=500.0, timestamp=BASE_TS,
        transaction_type="BANK_TRANSFER", beneficiary_id=new_ben.id,
    )
    below_amount = _create_transaction(
        db_session, cust, acc, amount=499.99, timestamp=BASE_TS,
        transaction_type="BANK_TRANSFER", beneficiary_id=new_ben.id,
    )
    over_age = _create_transaction(
        db_session, cust, acc, amount=600.0, timestamp=BASE_TS + timedelta(minutes=1),
        transaction_type="BANK_TRANSFER", beneficiary_id=new_ben.id,
    )

    assert (
        rule.evaluate(
            db_session, customer_id=cust.id, parameters=params, transaction_id=at_boundary.id
        ).matched
        is True
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust.id, parameters=params, transaction_id=below_amount.id
        ).matched
        is False
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust.id, parameters=params, transaction_id=over_age.id
        ).matched
        is False
    )


def test_new_beneficiary_disabled_and_invalid_config(db_session: Session) -> None:
    rule = NewBeneficiaryRule()
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"new_beneficiary_hours": 0})
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"min_amount": -10})

    cust, acc = _create_customer_and_account(db_session, "nb_dis")
    ben = Beneficiary(
        customer_id=cust.id,
        beneficiary_reference=f"BEN-DIS-{uuid.uuid4().hex[:8]}",
        beneficiary_name="Dis Ben",
        bank_name="Demo Bank",
        country_code="AZ",
        created_at=BASE_TS - timedelta(hours=1),
    )
    db_session.add(ben)
    db_session.flush()
    tx = _create_transaction(
        db_session, cust, acc, amount=1000.0, timestamp=BASE_TS,
        transaction_type="BANK_TRANSFER", beneficiary_id=ben.id,
    )
    _set_rule_state(db_session, "TXN_NEW_BENEFICIARY", is_enabled=False)

    res = TransactionDetectionEngine().evaluate_transaction(
        db_session, transaction_id=tx.id, rule_codes=["TXN_NEW_BENEFICIARY"]
    )[0]
    assert res.matched is False
    assert res.evidence["rule_enabled"] is False


# ---------------------------------------------------------------------------
# 5. TXN_GEO_ANOMALY
# ---------------------------------------------------------------------------


def test_txn_geo_anomaly_suspicious_normal_insufficient_and_boundary(db_session: Session) -> None:
    rule = GeoAnomalyRule()
    params = rule.resolve_parameters(None)  # lookback_days=30, impossible_travel_minutes=120

    # Insufficient history (no prior txns)
    cust_ins, acc_ins = _create_customer_and_account(db_session, "tgeo_ins")
    first = _create_transaction(
        db_session, cust_ins, acc_ins, amount=50.0, timestamp=BASE_TS, country_code="AZ", city="Baku"
    )
    res_ins = rule.evaluate(
        db_session, customer_id=cust_ins.id, parameters=params, transaction_id=first.id
    )
    assert res_ins.matched is False
    assert res_ins.evidence["prior_transaction_count"] == 0

    # Normal: same country within 30 mins
    cust_norm, acc_norm = _create_customer_and_account(db_session, "tgeo_norm")
    _create_transaction(
        db_session, cust_norm, acc_norm, amount=50.0, timestamp=BASE_TS - timedelta(minutes=30),
        country_code="AZ", city="Baku",
    )
    same_country = _create_transaction(
        db_session, cust_norm, acc_norm, amount=50.0, timestamp=BASE_TS,
        country_code="AZ", city="Ganja",
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust_norm.id, parameters=params, transaction_id=same_country.id
        ).matched
        is False
    )

    # Boundary: different country at exactly 120m -> True; at 121m -> False
    cust_b, acc_b = _create_customer_and_account(db_session, "tgeo_b")
    _create_transaction(
        db_session, cust_b, acc_b, amount=50.0, timestamp=BASE_TS - timedelta(minutes=120),
        country_code="AZ", city="Baku",
    )
    at_120 = _create_transaction(
        db_session, cust_b, acc_b, amount=50.0, timestamp=BASE_TS,
        country_code="GB", city="London",
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust_b.id, parameters=params, transaction_id=at_120.id
        ).matched
        is True
    )

    cust_b2, acc_b2 = _create_customer_and_account(db_session, "tgeo_b2")
    _create_transaction(
        db_session, cust_b2, acc_b2, amount=50.0, timestamp=BASE_TS - timedelta(minutes=121),
        country_code="AZ", city="Baku",
    )
    at_121 = _create_transaction(
        db_session, cust_b2, acc_b2, amount=50.0, timestamp=BASE_TS,
        country_code="GB", city="London",
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust_b2.id, parameters=params, transaction_id=at_121.id
        ).matched
        is False
    )


def test_txn_geo_anomaly_disabled_and_invalid_config(db_session: Session) -> None:
    rule = GeoAnomalyRule()
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"impossible_travel_minutes": 0})
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"lookback_days": -1})

    cust, acc = _create_customer_and_account(db_session, "tgeo_dis")
    _create_transaction(
        db_session, cust, acc, amount=50.0, timestamp=BASE_TS - timedelta(minutes=10),
        country_code="AZ", city="Baku",
    )
    tx = _create_transaction(
        db_session, cust, acc, amount=50.0, timestamp=BASE_TS, country_code="US", city="New York"
    )
    _set_rule_state(db_session, "TXN_GEO_ANOMALY", is_enabled=False)

    res = TransactionDetectionEngine().evaluate_transaction(
        db_session, transaction_id=tx.id, rule_codes=["TXN_GEO_ANOMALY"]
    )[0]
    assert res.matched is False
    assert res.evidence["rule_enabled"] is False


# ---------------------------------------------------------------------------
# 6. TXN_REPEATED_DECLINES
# ---------------------------------------------------------------------------


def test_repeated_declines_suspicious_normal_insufficient_and_boundary(db_session: Session) -> None:
    rule = RepeatedDeclinesRule()
    params = rule.resolve_parameters(None)  # window_minutes=30, min_declines=3

    # Insufficient history (1 declined tx)
    cust_ins, acc_ins = _create_customer_and_account(db_session, "rd_ins")
    d1 = _create_transaction(
        db_session, cust_ins, acc_ins, amount=40.0, timestamp=BASE_TS, transaction_status="DECLINED"
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust_ins.id, parameters=params, transaction_id=d1.id
        ).matched
        is False
    )

    # Boundary (3 declines in 30m -> True) vs Normal (target APPROVED -> False)
    cust, acc = _create_customer_and_account(db_session, "rd")
    _create_transaction(
        db_session, cust, acc, amount=40.0, timestamp=BASE_TS - timedelta(minutes=30),
        transaction_status="DECLINED",
    )
    _create_transaction(
        db_session, cust, acc, amount=40.0, timestamp=BASE_TS - timedelta(minutes=10),
        transaction_status="REJECTED",
    )
    third_decline = _create_transaction(
        db_session, cust, acc, amount=40.0, timestamp=BASE_TS, transaction_status="DECLINED"
    )
    approved_after = _create_transaction(
        db_session, cust, acc, amount=40.0, timestamp=BASE_TS + timedelta(minutes=1),
        transaction_status="APPROVED",
    )

    res_match = rule.evaluate(
        db_session, customer_id=cust.id, parameters=params, transaction_id=third_decline.id
    )
    assert res_match.matched is True
    assert res_match.evidence["declined_count"] == 3

    res_norm = rule.evaluate(
        db_session, customer_id=cust.id, parameters=params, transaction_id=approved_after.id
    )
    assert res_norm.matched is False


def test_repeated_declines_disabled_and_invalid_config(db_session: Session) -> None:
    rule = RepeatedDeclinesRule()
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"min_declines": 0})
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"unknown": 1})

    cust, acc = _create_customer_and_account(db_session, "rd_dis")
    tx = None
    for i in range(3):
        tx = _create_transaction(
            db_session, cust, acc, amount=40.0, timestamp=BASE_TS - timedelta(minutes=i),
            transaction_status="DECLINED",
        )
    assert tx is not None
    _set_rule_state(db_session, "TXN_REPEATED_DECLINES", is_enabled=False)

    res = TransactionDetectionEngine().evaluate_transaction(
        db_session, transaction_id=tx.id, rule_codes=["TXN_REPEATED_DECLINES"]
    )[0]
    assert res.matched is False
    assert res.evidence["rule_enabled"] is False


# ---------------------------------------------------------------------------
# 7. TXN_UNUSUAL_MERCHANT_ACTIVITY
# ---------------------------------------------------------------------------


def test_unusual_merchant_suspicious_normal_insufficient_and_boundary(db_session: Session) -> None:
    rule = UnusualMerchantActivityRule()
    params = rule.resolve_parameters(None)  # lookback_days=30, min_amount=1000.0

    # Insufficient history (0 prior txns)
    cust_ins, acc_ins = _create_customer_and_account(db_session, "uma_ins")
    tx_ins = _create_transaction(
        db_session, cust_ins, acc_ins, amount=1500.0, timestamp=BASE_TS,
        merchant_category="CRYPTO",
    )
    res_ins = rule.evaluate(
        db_session, customer_id=cust_ins.id, parameters=params, transaction_id=tx_ins.id
    )
    assert res_ins.matched is False
    assert res_ins.evidence["prior_transaction_count"] == 0

    # Normal: non-high-risk category or already seen category
    cust_norm, acc_norm = _create_customer_and_account(db_session, "uma_norm")
    _create_transaction(
        db_session, cust_norm, acc_norm, amount=100.0, timestamp=BASE_TS - timedelta(days=2),
        merchant_category="CRYPTO",
    )
    seen_cat = _create_transaction(
        db_session, cust_norm, acc_norm, amount=1500.0, timestamp=BASE_TS - timedelta(minutes=2),
        merchant_category="CRYPTO",
    )
    low_risk_cat = _create_transaction(
        db_session, cust_norm, acc_norm, amount=1500.0, timestamp=BASE_TS,
        merchant_category="GROCERIES",
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust_norm.id, parameters=params, transaction_id=seen_cat.id
        ).matched
        is False
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust_norm.id, parameters=params, transaction_id=low_risk_cat.id
        ).matched
        is False
    )

    # Boundary & Suspicious: prior GROCERIES, target CRYPTO at 1000.0 -> True; 999.99 -> False
    cust_b, acc_b = _create_customer_and_account(db_session, "uma_b")
    _create_transaction(
        db_session, cust_b, acc_b, amount=50.0, timestamp=BASE_TS - timedelta(days=5),
        merchant_category="GROCERIES",
    )
    below_min = _create_transaction(
        db_session, cust_b, acc_b, amount=999.99, timestamp=BASE_TS - timedelta(minutes=1),
        merchant_category="CRYPTO",
    )
    at_min = _create_transaction(
        db_session, cust_b, acc_b, amount=1000.0, timestamp=BASE_TS,
        merchant_category="ELECTRONICS",
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust_b.id, parameters=params, transaction_id=below_min.id
        ).matched
        is False
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust_b.id, parameters=params, transaction_id=at_min.id
        ).matched
        is True
    )


def test_unusual_merchant_disabled_and_invalid_config(db_session: Session) -> None:
    rule = UnusualMerchantActivityRule()
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"high_risk_categories": [""]})
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"high_risk_categories": "CRYPTO"})
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"min_amount": -1})

    cust, acc = _create_customer_and_account(db_session, "uma_dis")
    _create_transaction(
        db_session, cust, acc, amount=50.0, timestamp=BASE_TS - timedelta(days=1),
        merchant_category="GROCERIES",
    )
    tx = _create_transaction(
        db_session, cust, acc, amount=2000.0, timestamp=BASE_TS, merchant_category="CRYPTO"
    )
    _set_rule_state(db_session, "TXN_UNUSUAL_MERCHANT_ACTIVITY", is_enabled=False)

    res = TransactionDetectionEngine().evaluate_transaction(
        db_session, transaction_id=tx.id, rule_codes=["TXN_UNUSUAL_MERCHANT_ACTIVITY"]
    )[0]
    assert res.matched is False
    assert res.evidence["rule_enabled"] is False


# ---------------------------------------------------------------------------
# Engine integration, determinism, and UTC handling
# ---------------------------------------------------------------------------


def test_transaction_engine_integration_determinism_and_utc(db_session: Session) -> None:
    engine = TransactionDetectionEngine()
    assert len(engine.rules) == len(ALL_TRANSACTION_RULES) == 7

    cust, acc = _create_customer_and_account(db_session, "eng")
    _create_transaction(
        db_session, cust, acc, amount=50.0, timestamp=BASE_TS - timedelta(days=2),
        merchant_category="GROCERIES", country_code="AZ", city="Baku",
    )
    target = _create_transaction(
        db_session, cust, acc, amount=2000.0, timestamp=BASE_TS,
        merchant_category="CRYPTO", country_code="AZ", city="Baku",
    )

    first_run: list[RuleEvaluationResult] = engine.evaluate_transaction(
        db_session, transaction_id=target.id
    )
    second_run: list[RuleEvaluationResult] = engine.evaluate_transaction(
        db_session, transaction_id=target.id
    )

    assert len(first_run) == 7
    assert [r.model_dump() for r in first_run] == [r.model_dump() for r in second_run]

    for item in first_run:
        assert item.rule_category == "TRANSACTION"
        assert item.detection_timestamp.tzinfo is not None
        assert item.detection_timestamp.utcoffset() == timedelta(0)

    # Customer-level evaluation
    cust_results = engine.evaluate_customer_transactions(db_session, customer_id=cust.id, limit=1)
    assert len(cust_results) == 7

    with pytest.raises(ValueError, match="Unknown transaction rule"):
        engine.evaluate_transaction(db_session, transaction_id=target.id, rule_codes=["NO_SUCH_RULE"])
