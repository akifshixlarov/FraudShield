"""Unit and integration tests for Phase 2 Account Takeover (ATO) rules & engine."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app.detection.account_takeover.engine import AccountTakeoverDetectionEngine
from app.detection.account_takeover.rules import (
    ALL_ATO_RULES,
    FailedLoginBurstRule,
    GeoAnomalyRule,
    HighValueTransferAfterNewLoginRule,
    NewBeneficiaryAfterLoginRule,
    NewDeviceRule,
    NewIPRule,
    PasswordChangeActivityRule,
)
from app.detection.account_takeover.rules._helpers import ensure_utc
from app.detection.base import InvalidRuleConfigError, RuleEvaluationResult
from app.models.account import Account
from app.models.beneficiary import Beneficiary
from app.models.customer import Customer
from app.models.device import Device
from app.models.fraud_rule import FraudRule
from app.models.login_event import LoginEvent
from app.models.security_event import CustomerSecurityEvent
from app.models.transaction import Transaction

pytestmark = pytest.mark.usefixtures("seeded_module")

BASE_TS = datetime(2026, 12, 5, 14, 0, 0, tzinfo=timezone.utc)


def _create_customer_and_account(db: Session, tag: str) -> tuple[Customer, Account]:
    uid = uuid.uuid4().hex[:8]
    customer = Customer(
        customer_reference=f"CUST-ATO-{tag}-{uid}",
        first_name="Ato",
        last_name="Customer",
        email=f"ato-{tag}-{uid}@example.test",
        phone_number="+994501112244",
        customer_status="ACTIVE",
    )
    db.add(customer)
    db.flush()

    account = Account(
        customer_id=customer.id,
        account_reference=f"ACC-ATO-{tag}-{uid}",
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
    is_trusted: bool = True,
    seen_at: datetime = BASE_TS,
) -> Device:
    device = Device(
        customer_id=customer.id,
        device_reference=f"DEV-{uuid.uuid4().hex[:12]}",
        device_type="WEB",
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
    timestamp: datetime,
    device_id: uuid.UUID | None = None,
    ip_address: str = "10.0.0.1",
    country_code: str = "AZ",
    city: str = "Baku",
    authentication_method: str = "PASSWORD",
    authentication_status: str = "SUCCESS",
) -> LoginEvent:
    event = LoginEvent(
        customer_id=customer.id,
        device_id=device_id,
        ip_address=ip_address,
        country_code=country_code,
        city=city,
        authentication_method=authentication_method,
        authentication_status=authentication_status,
        event_timestamp=timestamp,
        created_at=timestamp,
    )
    db.add(event)
    db.flush()
    return event


def _create_security_event(
    db: Session,
    customer: Customer,
    *,
    timestamp: datetime,
    event_type: str = "PASSWORD_CHANGE",
    device_id: uuid.UUID | None = None,
    ip_address: str = "10.0.0.1",
    country_code: str = "AZ",
    city: str = "Baku",
) -> CustomerSecurityEvent:
    sec = CustomerSecurityEvent(
        customer_id=customer.id,
        device_id=device_id,
        ip_address=ip_address,
        country_code=country_code,
        city=city,
        event_type=event_type,
        event_timestamp=timestamp,
        created_at=timestamp,
    )
    db.add(sec)
    db.flush()
    return sec


def _create_beneficiary(
    db: Session,
    customer: Customer,
    *,
    created_at: datetime,
) -> Beneficiary:
    ben = Beneficiary(
        customer_id=customer.id,
        beneficiary_reference=f"BEN-ATO-{uuid.uuid4().hex[:10]}",
        beneficiary_name="Transfer Recipient",
        bank_name="Demo Bank",
        country_code="AZ",
        created_at=created_at,
    )
    db.add(ben)
    db.flush()
    return ben


def _create_transfer(
    db: Session,
    customer: Customer,
    account: Account,
    *,
    amount: float,
    timestamp: datetime,
    transaction_type: str = "BANK_TRANSFER",
) -> Transaction:
    tx = Transaction(
        transaction_reference=f"TX-ATO-{uuid.uuid4().hex[:14]}",
        customer_id=customer.id,
        account_id=account.id,
        amount=Decimal(f"{amount:.2f}"),
        currency="USD",
        merchant_name="Global Wire Clearing",
        merchant_category="WIRE_TRANSFER",
        transaction_type=transaction_type,
        transaction_channel="WEB",
        transaction_status="APPROVED",
        country_code="AZ",
        city="Baku",
        transaction_timestamp=timestamp,
        created_at=timestamp,
    )
    db.add(tx)
    db.flush()
    return tx


def _set_rule_enabled(db: Session, rule_code: str, enabled: bool) -> None:
    rule = db.query(FraudRule).filter(FraudRule.rule_code == rule_code).one()
    rule.is_enabled = enabled
    db.flush()


# ---------------------------------------------------------------------------
# 1. ATO_NEW_DEVICE
# ---------------------------------------------------------------------------


def test_ato_new_device_suspicious_normal_insufficient_and_boundary(db_session: Session) -> None:
    rule = NewDeviceRule()
    default_params = rule.resolve_parameters(None)

    # Insufficient history (no login events)
    cust_ins, _ = _create_customer_and_account(db_session, "nd_ins")
    res_ins = rule.evaluate(db_session, customer_id=cust_ins.id, parameters=default_params)
    assert res_ins.matched is False
    assert res_ins.evidence["login_event_found"] is False

    # Normal: trusted device seen in prior SUCCESS login
    cust, _ = _create_customer_and_account(db_session, "nd")
    trusted_dev = _create_device(db_session, cust, is_trusted=True)
    _create_login(
        db_session, cust, timestamp=BASE_TS - timedelta(days=2), device_id=trusted_dev.id
    )
    normal_login = _create_login(
        db_session, cust, timestamp=BASE_TS - timedelta(hours=1), device_id=trusted_dev.id
    )
    assert (
        rule.evaluate(
            db_session,
            customer_id=cust.id,
            parameters=default_params,
            login_event_id=normal_login.id,
        ).matched
        is False
    )

    # Suspicious: unseen untrusted device
    untrusted_dev = _create_device(db_session, cust, is_trusted=False)
    _create_login(
        db_session, cust, timestamp=BASE_TS - timedelta(minutes=30), device_id=untrusted_dev.id
    )
    seen_untrusted_login = _create_login(
        db_session, cust, timestamp=BASE_TS, device_id=untrusted_dev.id
    )
    assert (
        rule.evaluate(
            db_session,
            customer_id=cust.id,
            parameters=default_params,
            login_event_id=seen_untrusted_login.id,
        ).matched
        is True
    )

    # Boundary on require_trusted=False vs True for a previously-seen untrusted device
    relaxed_params = rule.resolve_parameters({"require_trusted": False})
    assert (
        rule.evaluate(
            db_session,
            customer_id=cust.id,
            parameters=relaxed_params,
            login_event_id=seen_untrusted_login.id,
        ).matched
        is False
    )


def test_ato_new_device_disabled_and_invalid_config(db_session: Session) -> None:
    rule = NewDeviceRule()
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"require_trusted": "yes"})
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"unknown_key": True})

    cust, _ = _create_customer_and_account(db_session, "nd_dis")
    untrusted_dev = _create_device(db_session, cust, is_trusted=False)
    login = _create_login(db_session, cust, timestamp=BASE_TS, device_id=untrusted_dev.id)
    _set_rule_enabled(db_session, "ATO_NEW_DEVICE", False)

    res = AccountTakeoverDetectionEngine().evaluate_customer_security(
        db_session, customer_id=cust.id, login_event_id=login.id, rule_codes=["ATO_NEW_DEVICE"]
    )[0]
    assert res.matched is False
    assert res.evidence["rule_enabled"] is False


# ---------------------------------------------------------------------------
# 2. ATO_NEW_IP
# ---------------------------------------------------------------------------


def test_ato_new_ip_suspicious_normal_insufficient_and_boundary(db_session: Session) -> None:
    rule = NewIPRule()
    params = rule.resolve_parameters(None)  # lookback_days=30

    # Insufficient history (first login, no prior successes)
    cust_ins, _ = _create_customer_and_account(db_session, "nip_ins")
    first_login = _create_login(db_session, cust_ins, timestamp=BASE_TS, ip_address="198.51.100.1")
    res_ins = rule.evaluate(
        db_session, customer_id=cust_ins.id, parameters=params, login_event_id=first_login.id
    )
    assert res_ins.matched is False
    assert res_ins.evidence["insufficient_history"] is True

    # Normal & Boundary: prior login at exactly 30 days ago with same IP -> included -> False
    cust, _ = _create_customer_and_account(db_session, "nip")
    _create_login(
        db_session, cust, timestamp=BASE_TS - timedelta(days=30), ip_address="10.10.10.1"
    )
    same_ip = _create_login(
        db_session, cust, timestamp=BASE_TS - timedelta(minutes=10), ip_address="10.10.10.1"
    )
    unfamiliar_ip = _create_login(
        db_session, cust, timestamp=BASE_TS, ip_address="203.0.113.55"
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust.id, parameters=params, login_event_id=same_ip.id
        ).matched
        is False
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust.id, parameters=params, login_event_id=unfamiliar_ip.id
        ).matched
        is True
    )

    # Boundary outside 30-day lookback (30d + 1m ago) -> insufficient history -> False
    cust_out, _ = _create_customer_and_account(db_session, "nip_out")
    _create_login(
        db_session,
        cust_out,
        timestamp=BASE_TS - timedelta(days=30, minutes=1),
        ip_address="10.10.10.1",
    )
    after_window = _create_login(
        db_session, cust_out, timestamp=BASE_TS, ip_address="203.0.113.99"
    )
    res_out = rule.evaluate(
        db_session, customer_id=cust_out.id, parameters=params, login_event_id=after_window.id
    )
    assert res_out.matched is False
    assert res_out.evidence["insufficient_history"] is True


def test_ato_new_ip_disabled_and_invalid_config(db_session: Session) -> None:
    rule = NewIPRule()
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"lookback_days": 0})
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"lookback_days": True})
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"lookback_days": 3.5})

    cust, _ = _create_customer_and_account(db_session, "nip_dis")
    _create_login(db_session, cust, timestamp=BASE_TS - timedelta(days=1), ip_address="10.0.0.1")
    login = _create_login(db_session, cust, timestamp=BASE_TS, ip_address="203.0.113.88")
    _set_rule_enabled(db_session, "ATO_NEW_IP", False)

    res = AccountTakeoverDetectionEngine().evaluate_customer_security(
        db_session, customer_id=cust.id, login_event_id=login.id, rule_codes=["ATO_NEW_IP"]
    )[0]
    assert res.matched is False
    assert res.evidence["rule_enabled"] is False


# ---------------------------------------------------------------------------
# 3. ATO_FAILED_LOGIN_BURST
# ---------------------------------------------------------------------------


def test_ato_failed_login_burst_scenarios_and_boundary(db_session: Session) -> None:
    rule = FailedLoginBurstRule()
    params = rule.resolve_parameters(None)  # window_minutes=15, min_failed_attempts=4

    # Insufficient history (no failed logins)
    cust_ins, _ = _create_customer_and_account(db_session, "flb_ins")
    _create_login(db_session, cust_ins, timestamp=BASE_TS, authentication_status="SUCCESS")
    res_ins = rule.evaluate(db_session, customer_id=cust_ins.id, parameters=params)
    assert res_ins.matched is False
    assert res_ins.evidence["failed_attempt_count"] == 0

    # Normal (3 failed attempts < 4) vs Boundary/Suspicious (4 failed attempts in 15m -> True)
    cust, _ = _create_customer_and_account(db_session, "flb")
    f1 = _create_login(
        db_session, cust, timestamp=BASE_TS - timedelta(minutes=15), authentication_status="FAILED"
    )
    _create_login(
        db_session, cust, timestamp=BASE_TS - timedelta(minutes=10), authentication_status="BLOCKED"
    )
    f3 = _create_login(
        db_session, cust, timestamp=BASE_TS - timedelta(minutes=5), authentication_status="FAILED"
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust.id, parameters=params, login_event_id=f3.id
        ).matched
        is False
    )

    f4 = _create_login(
        db_session, cust, timestamp=BASE_TS, authentication_status="FAILED"
    )
    res_4 = rule.evaluate(db_session, customer_id=cust.id, parameters=params, login_event_id=f4.id)
    assert res_4.matched is True
    assert res_4.evidence["failed_attempt_count"] == 4
    assert str(f1.id) in res_4.evidence["event_ids"]


def test_ato_failed_login_burst_disabled_and_invalid_config(db_session: Session) -> None:
    rule = FailedLoginBurstRule()
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"window_minutes": 0})
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"min_failed_attempts": True})

    cust, _ = _create_customer_and_account(db_session, "flb_dis")
    last = None
    for i in range(4):
        last = _create_login(
            db_session,
            cust,
            timestamp=BASE_TS - timedelta(minutes=i),
            authentication_status="FAILED",
        )
    assert last is not None
    _set_rule_enabled(db_session, "ATO_FAILED_LOGIN_BURST", False)

    res = AccountTakeoverDetectionEngine().evaluate_customer_security(
        db_session,
        customer_id=cust.id,
        login_event_id=last.id,
        rule_codes=["ATO_FAILED_LOGIN_BURST"],
    )[0]
    assert res.matched is False
    assert res.evidence["rule_enabled"] is False


# ---------------------------------------------------------------------------
# 4. ATO_GEO_ANOMALY
# ---------------------------------------------------------------------------


def test_ato_geo_anomaly_scenarios_and_boundary(db_session: Session) -> None:
    rule = GeoAnomalyRule()
    params = rule.resolve_parameters(None)  # lookback_days=30, impossible_travel_minutes=120

    # Insufficient history (single login)
    cust_ins, _ = _create_customer_and_account(db_session, "ageo_ins")
    only_login = _create_login(db_session, cust_ins, timestamp=BASE_TS, country_code="AZ")
    res_ins = rule.evaluate(
        db_session, customer_id=cust_ins.id, parameters=params, login_event_id=only_login.id
    )
    assert res_ins.matched is False
    assert res_ins.evidence["impossible_travel_detected"] is False
    assert res_ins.evidence["unusual_country_detected"] is False

    # Normal: same country in baseline & recent
    cust_norm, _ = _create_customer_and_account(db_session, "ageo_norm")
    _create_login(
        db_session, cust_norm, timestamp=BASE_TS - timedelta(days=3), country_code="AZ", city="Baku"
    )
    norm_login = _create_login(
        db_session, cust_norm, timestamp=BASE_TS, country_code="AZ", city="Ganja"
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust_norm.id, parameters=params, login_event_id=norm_login.id
        ).matched
        is False
    )

    # Boundary on impossible_travel_minutes=120 (with AZ already in baseline)
    cust_b1, _ = _create_customer_and_account(db_session, "ageo_b1")
    _create_login(db_session, cust_b1, timestamp=BASE_TS - timedelta(days=5), country_code="AZ")
    _create_login(
        db_session, cust_b1, timestamp=BASE_TS - timedelta(minutes=120), country_code="DE", city="Berlin"
    )
    at_120 = _create_login(db_session, cust_b1, timestamp=BASE_TS, country_code="AZ", city="Baku")
    res_120 = rule.evaluate(
        db_session, customer_id=cust_b1.id, parameters=params, login_event_id=at_120.id
    )
    assert res_120.matched is True
    assert res_120.evidence["impossible_travel_detected"] is True

    cust_b2, _ = _create_customer_and_account(db_session, "ageo_b2")
    _create_login(db_session, cust_b2, timestamp=BASE_TS - timedelta(days=5), country_code="AZ")
    _create_login(
        db_session, cust_b2, timestamp=BASE_TS - timedelta(minutes=121), country_code="DE", city="Berlin"
    )
    at_121 = _create_login(db_session, cust_b2, timestamp=BASE_TS, country_code="AZ", city="Baku")
    res_121 = rule.evaluate(
        db_session, customer_id=cust_b2.id, parameters=params, login_event_id=at_121.id
    )
    assert res_121.matched is False


def test_ato_geo_anomaly_disabled_and_invalid_config(db_session: Session) -> None:
    rule = GeoAnomalyRule()
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"impossible_travel_minutes": 0})
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"lookback_days": False})

    cust, _ = _create_customer_and_account(db_session, "ageo_dis")
    _create_login(db_session, cust, timestamp=BASE_TS - timedelta(minutes=10), country_code="AZ")
    login = _create_login(db_session, cust, timestamp=BASE_TS, country_code="US", city="New York")
    _set_rule_enabled(db_session, "ATO_GEO_ANOMALY", False)

    res = AccountTakeoverDetectionEngine().evaluate_customer_security(
        db_session, customer_id=cust.id, login_event_id=login.id, rule_codes=["ATO_GEO_ANOMALY"]
    )[0]
    assert res.matched is False
    assert res.evidence["rule_enabled"] is False


# ---------------------------------------------------------------------------
# 5. ATO_PASSWORD_CHANGE_ACTIVITY
# ---------------------------------------------------------------------------


def test_ato_password_change_scenarios_and_boundary(db_session: Session) -> None:
    rule = PasswordChangeActivityRule()
    params = rule.resolve_parameters(None)  # window_minutes=60

    # Insufficient history (no security events)
    cust_ins, _ = _create_customer_and_account(db_session, "pw_ins")
    res_ins = rule.evaluate(db_session, customer_id=cust_ins.id, parameters=params)
    assert res_ins.matched is False
    assert res_ins.evidence["security_event_found"] is False

    # Normal: trusted device, known IP, no follow-up within 60 minutes
    cust_norm, acc_norm = _create_customer_and_account(db_session, "pw_norm")
    trusted_dev = _create_device(db_session, cust_norm, is_trusted=True)
    _create_login(
        db_session,
        cust_norm,
        timestamp=BASE_TS - timedelta(days=1),
        device_id=trusted_dev.id,
        ip_address="10.0.0.5",
    )
    _create_security_event(
        db_session,
        cust_norm,
        timestamp=BASE_TS,
        device_id=trusted_dev.id,
        ip_address="10.0.0.5",
    )
    # Outbound transfer at 61 minutes (outside 60m window)
    _create_transfer(
        db_session, cust_norm, acc_norm, amount=500.0, timestamp=BASE_TS + timedelta(minutes=61)
    )
    assert rule.evaluate(db_session, customer_id=cust_norm.id, parameters=params).matched is False

    # Boundary & Suspicious: follow-up transfer at exactly 60 minutes -> True
    cust_susp, acc_susp = _create_customer_and_account(db_session, "pw_susp")
    trusted_dev2 = _create_device(db_session, cust_susp, is_trusted=True)
    _create_login(
        db_session,
        cust_susp,
        timestamp=BASE_TS - timedelta(days=1),
        device_id=trusted_dev2.id,
        ip_address="10.0.0.5",
    )
    _create_security_event(
        db_session,
        cust_susp,
        timestamp=BASE_TS,
        device_id=trusted_dev2.id,
        ip_address="10.0.0.5",
    )
    _create_transfer(
        db_session, cust_susp, acc_susp, amount=500.0, timestamp=BASE_TS + timedelta(minutes=60)
    )
    res_match = rule.evaluate(db_session, customer_id=cust_susp.id, parameters=params)
    assert res_match.matched is True
    assert len(res_match.evidence["followup_transaction_ids"]) == 1


def test_ato_password_change_disabled_and_invalid_config(db_session: Session) -> None:
    rule = PasswordChangeActivityRule()
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"window_minutes": 0})
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"event_types": []})

    cust, _ = _create_customer_and_account(db_session, "pw_dis")
    _create_security_event(db_session, cust, timestamp=BASE_TS, device_id=None)
    _set_rule_enabled(db_session, "ATO_PASSWORD_CHANGE_ACTIVITY", False)

    res = AccountTakeoverDetectionEngine().evaluate_customer_security(
        db_session, customer_id=cust.id, rule_codes=["ATO_PASSWORD_CHANGE_ACTIVITY"]
    )[0]
    assert res.matched is False
    assert res.evidence["rule_enabled"] is False


# ---------------------------------------------------------------------------
# 6. ATO_NEW_BENEFICIARY_AFTER_LOGIN
# ---------------------------------------------------------------------------


def test_ato_new_beneficiary_after_login_scenarios_and_boundary(db_session: Session) -> None:
    rule = NewBeneficiaryAfterLoginRule()
    params = rule.resolve_parameters(None)  # window_minutes=60

    # Insufficient history (no SUCCESS login)
    cust_ins, _ = _create_customer_and_account(db_session, "nbal_ins")
    res_ins = rule.evaluate(db_session, customer_id=cust_ins.id, parameters=params)
    assert res_ins.matched is False
    assert res_ins.evidence["success_login_found"] is False

    # Normal: non-suspicious login followed by beneficiary at 10m -> False
    cust_norm, _ = _create_customer_and_account(db_session, "nbal_norm")
    trusted_dev = _create_device(db_session, cust_norm, is_trusted=True)
    _create_login(
        db_session,
        cust_norm,
        timestamp=BASE_TS - timedelta(days=2),
        device_id=trusted_dev.id,
        ip_address="10.0.0.1",
        country_code="AZ",
    )
    norm_login = _create_login(
        db_session,
        cust_norm,
        timestamp=BASE_TS,
        device_id=trusted_dev.id,
        ip_address="10.0.0.1",
        country_code="AZ",
    )
    _create_beneficiary(db_session, cust_norm, created_at=BASE_TS + timedelta(minutes=10))
    assert (
        rule.evaluate(
            db_session, customer_id=cust_norm.id, parameters=params, login_event_id=norm_login.id
        ).matched
        is False
    )

    # Boundary: suspicious login with beneficiary at 60m (True) vs 61m (False)
    cust_b, _ = _create_customer_and_account(db_session, "nbal_b")
    untrusted_dev = _create_device(db_session, cust_b, is_trusted=False)
    susp_login = _create_login(
        db_session, cust_b, timestamp=BASE_TS, device_id=untrusted_dev.id
    )
    _create_beneficiary(db_session, cust_b, created_at=BASE_TS + timedelta(minutes=61))
    assert (
        rule.evaluate(
            db_session, customer_id=cust_b.id, parameters=params, login_event_id=susp_login.id
        ).matched
        is False
    )
    _create_beneficiary(db_session, cust_b, created_at=BASE_TS + timedelta(minutes=60))
    assert (
        rule.evaluate(
            db_session, customer_id=cust_b.id, parameters=params, login_event_id=susp_login.id
        ).matched
        is True
    )


def test_ato_new_beneficiary_after_login_disabled_and_invalid_config(db_session: Session) -> None:
    rule = NewBeneficiaryAfterLoginRule()
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"window_minutes": 0})
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"window_minutes": True})

    cust, _ = _create_customer_and_account(db_session, "nbal_dis")
    untrusted_dev = _create_device(db_session, cust, is_trusted=False)
    login = _create_login(db_session, cust, timestamp=BASE_TS, device_id=untrusted_dev.id)
    _create_beneficiary(db_session, cust, created_at=BASE_TS + timedelta(minutes=5))
    _set_rule_enabled(db_session, "ATO_NEW_BENEFICIARY_AFTER_LOGIN", False)

    res = AccountTakeoverDetectionEngine().evaluate_customer_security(
        db_session,
        customer_id=cust.id,
        login_event_id=login.id,
        rule_codes=["ATO_NEW_BENEFICIARY_AFTER_LOGIN"],
    )[0]
    assert res.matched is False
    assert res.evidence["rule_enabled"] is False


# ---------------------------------------------------------------------------
# 7. ATO_HIGH_VALUE_TRANSFER_AFTER_NEW_LOGIN
# ---------------------------------------------------------------------------


def test_ato_high_value_transfer_after_new_login_scenarios_and_boundary(db_session: Session) -> None:
    rule = HighValueTransferAfterNewLoginRule()
    params = rule.resolve_parameters(None)  # window_minutes=60, min_amount=3000.0

    # Insufficient history (no SUCCESS login)
    cust_ins, _ = _create_customer_and_account(db_session, "hv_ins")
    res_ins = rule.evaluate(db_session, customer_id=cust_ins.id, parameters=params)
    assert res_ins.matched is False
    assert res_ins.evidence["success_login_found"] is False

    # Normal: familiar login + high-value transfer -> False
    cust_norm, acc_norm = _create_customer_and_account(db_session, "hv_norm")
    trusted_dev = _create_device(db_session, cust_norm, is_trusted=True)
    _create_login(
        db_session,
        cust_norm,
        timestamp=BASE_TS - timedelta(days=2),
        device_id=trusted_dev.id,
        ip_address="10.0.0.1",
        country_code="AZ",
    )
    norm_login = _create_login(
        db_session,
        cust_norm,
        timestamp=BASE_TS,
        device_id=trusted_dev.id,
        ip_address="10.0.0.1",
        country_code="AZ",
    )
    _create_transfer(
        db_session, cust_norm, acc_norm, amount=5000.0, timestamp=BASE_TS + timedelta(minutes=10)
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust_norm.id, parameters=params, login_event_id=norm_login.id
        ).matched
        is False
    )

    # Boundary: unfamiliar login + transfer 2999.99 (False) vs 3000.0 at 60m (True)
    cust_b, acc_b = _create_customer_and_account(db_session, "hv_b")
    untrusted_dev = _create_device(db_session, cust_b, is_trusted=False)
    susp_login = _create_login(
        db_session, cust_b, timestamp=BASE_TS, device_id=untrusted_dev.id
    )
    _create_transfer(
        db_session, cust_b, acc_b, amount=2999.99, timestamp=BASE_TS + timedelta(minutes=10)
    )
    assert (
        rule.evaluate(
            db_session, customer_id=cust_b.id, parameters=params, login_event_id=susp_login.id
        ).matched
        is False
    )
    _create_transfer(
        db_session, cust_b, acc_b, amount=3000.0, timestamp=BASE_TS + timedelta(minutes=60)
    )
    res_match = rule.evaluate(
        db_session, customer_id=cust_b.id, parameters=params, login_event_id=susp_login.id
    )
    assert res_match.matched is True
    assert res_match.evidence["amount"] == 3000.0


def test_ato_high_value_transfer_disabled_and_invalid_config(db_session: Session) -> None:
    rule = HighValueTransferAfterNewLoginRule()
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"window_minutes": 0})
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"min_amount": -100})
    with pytest.raises(InvalidRuleConfigError):
        rule.resolve_parameters({"min_amount": True})

    cust, acc = _create_customer_and_account(db_session, "hv_dis")
    untrusted_dev = _create_device(db_session, cust, is_trusted=False)
    login = _create_login(db_session, cust, timestamp=BASE_TS, device_id=untrusted_dev.id)
    _create_transfer(
        db_session, cust, acc, amount=5000.0, timestamp=BASE_TS + timedelta(minutes=5)
    )
    _set_rule_enabled(db_session, "ATO_HIGH_VALUE_TRANSFER_AFTER_NEW_LOGIN", False)

    res = AccountTakeoverDetectionEngine().evaluate_customer_security(
        db_session,
        customer_id=cust.id,
        login_event_id=login.id,
        rule_codes=["ATO_HIGH_VALUE_TRANSFER_AFTER_NEW_LOGIN"],
    )[0]
    assert res.matched is False
    assert res.evidence["rule_enabled"] is False


# ---------------------------------------------------------------------------
# Engine integration, determinism, and UTC handling
# ---------------------------------------------------------------------------


def test_ato_engine_integration_determinism_and_utc(db_session: Session) -> None:
    engine = AccountTakeoverDetectionEngine()
    assert len(engine.rule_codes) == len(ALL_ATO_RULES) == 7

    cust, acc = _create_customer_and_account(db_session, "ato_eng")
    untrusted_dev = _create_device(db_session, cust, is_trusted=False)
    login = _create_login(db_session, cust, timestamp=BASE_TS, device_id=untrusted_dev.id)
    _create_security_event(db_session, cust, timestamp=BASE_TS + timedelta(minutes=5))
    _create_beneficiary(db_session, cust, created_at=BASE_TS + timedelta(minutes=10))
    _create_transfer(db_session, cust, acc, amount=4000.0, timestamp=BASE_TS + timedelta(minutes=15))

    first_run: list[RuleEvaluationResult] = engine.evaluate_customer_security(
        db_session, customer_id=cust.id, login_event_id=login.id
    )
    second_run: list[RuleEvaluationResult] = engine.evaluate_customer_security(
        db_session, customer_id=cust.id, login_event_id=login.id
    )

    assert len(first_run) == 7
    assert [r.model_dump() for r in first_run] == [r.model_dump() for r in second_run]

    for item in first_run:
        assert item.rule_category == "ACCOUNT_TAKEOVER"
        assert item.detection_timestamp.tzinfo is not None
        assert item.detection_timestamp.utcoffset() == timedelta(0)

    naive_dt = datetime(2026, 12, 5, 10, 0, 0)
    assert ensure_utc(naive_dt).tzinfo == timezone.utc
    plus4_dt = datetime(2026, 12, 5, 14, 0, 0, tzinfo=timezone(timedelta(hours=4)))
    assert ensure_utc(plus4_dt) == datetime(2026, 12, 5, 10, 0, 0, tzinfo=timezone.utc)

    with pytest.raises(ValueError, match="Unknown ATO rule"):
        engine.evaluate_customer_security(
            db_session, customer_id=cust.id, rule_codes=["NO_SUCH_ATO_RULE"]
        )
