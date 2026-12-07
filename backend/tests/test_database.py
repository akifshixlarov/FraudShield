"""Database schema, constraints, ORM relationships, and monetary precision tests."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import (
    Account,
    Analyst,
    Beneficiary,
    Card,
    Customer,
    Device,
    FraudRule,
    Transaction,
    User,
    UserRole,
)


def _make_customer(db: Session, suffix: str | None = None) -> Customer:
    tag = suffix or uuid.uuid4().hex[:8]
    customer = Customer(
        customer_reference=f"CUST-TEST-{tag}",
        first_name="Test",
        last_name="Customer",
        email=f"cust.{tag}@example.test",
        phone_number="+994501112233",
        customer_status="ACTIVE",
    )
    db.add(customer)
    db.flush()
    return customer


def _make_account(db: Session, customer: Customer, suffix: str | None = None) -> Account:
    tag = suffix or uuid.uuid4().hex[:8]
    account = Account(
        customer_id=customer.id,
        account_reference=f"ACC-TEST-{tag}",
        account_type="CHECKING",
        currency="AZN",
        account_status="ACTIVE",
    )
    db.add(account)
    db.flush()
    return account


def test_database_connectivity(db_session: Session) -> None:
    """Verify PostgreSQL test database connectivity."""
    result = db_session.scalar(text("SELECT 1"))
    assert result == 1


def test_orm_relationships_customer_graph(db_session: Session) -> None:
    """Verify Customer -> Accounts -> Cards, Customer -> Devices, and Customer -> Beneficiaries."""
    now = datetime.now(timezone.utc)
    customer = _make_customer(db_session)
    account = _make_account(db_session, customer)

    card = Card(
        account_id=account.id,
        card_reference=f"CARD-{uuid.uuid4().hex[:8]}****1234",
        card_type="DEBIT",
        card_status="ACTIVE",
        issued_at=now - timedelta(days=30),
        expires_at=now + timedelta(days=365),
    )
    device = Device(
        customer_id=customer.id,
        device_reference=f"DEV-TEST-{uuid.uuid4().hex[:8]}",
        device_type="MOBILE",
        operating_system="iOS 18",
        browser="Safari",
        first_seen_at=now - timedelta(days=10),
        last_seen_at=now,
        is_trusted=True,
    )
    beneficiary = Beneficiary(
        customer_id=customer.id,
        beneficiary_reference=f"BEN-TEST-{uuid.uuid4().hex[:8]}",
        beneficiary_name="Test Beneficiary",
        bank_name="Caspian Test Bank",
        country_code="AZ",
        is_active=True,
    )
    db_session.add_all([card, device, beneficiary])
    db_session.flush()
    db_session.expire_all()

    loaded_customer = db_session.get(Customer, customer.id)
    assert loaded_customer is not None
    assert len(loaded_customer.accounts) == 1
    assert loaded_customer.accounts[0].id == account.id
    assert len(loaded_customer.accounts[0].cards) == 1
    assert loaded_customer.accounts[0].cards[0].id == card.id
    assert len(loaded_customer.devices) == 1
    assert loaded_customer.devices[0].id == device.id
    assert len(loaded_customer.beneficiaries) == 1
    assert loaded_customer.beneficiaries[0].id == beneficiary.id


def test_orm_relationship_user_analyst(db_session: Session) -> None:
    """Verify one-to-one User <-> Analyst ORM relationship."""
    tag = uuid.uuid4().hex[:8]
    user = User(
        username=f"analyst_{tag}",
        email=f"analyst_{tag}@fraudshield.example.com",
        password_hash=hash_password("StrongPass!2026"),
        role=UserRole.ANALYST,
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()

    analyst = Analyst(
        user_id=user.id,
        employee_code=f"EMP-{tag}",
        display_name="Test Analyst",
        department="Fraud Operations",
    )
    db_session.add(analyst)
    db_session.flush()
    db_session.expire_all()

    loaded_user = db_session.get(User, user.id)
    assert loaded_user is not None
    assert loaded_user.analyst_profile is not None
    assert loaded_user.analyst_profile.id == analyst.id
    assert loaded_user.analyst_profile.user.id == user.id


def test_foreign_key_constraints_enforced(db_session: Session) -> None:
    """Verify foreign key constraints reject orphaned child records."""
    missing_id = uuid.uuid4()

    orphan_account = Account(
        customer_id=missing_id,
        account_reference=f"ACC-ORPHAN-{uuid.uuid4().hex[:8]}",
        account_type="CHECKING",
        currency="USD",
        account_status="ACTIVE",
    )
    db_session.add(orphan_account)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    orphan_card = Card(
        account_id=missing_id,
        card_reference=f"CARD-ORPHAN-{uuid.uuid4().hex[:6]}",
        card_type="CREDIT",
        card_status="ACTIVE",
        issued_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(days=365),
    )
    db_session.add(orphan_card)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_required_fields_not_null(db_session: Session) -> None:
    """Verify NOT NULL constraints reject missing required fields."""
    incomplete_customer = Customer(
        customer_reference=f"CUST-NULL-{uuid.uuid4().hex[:8]}",
        first_name="MissingEmail",
        last_name="User",
        email=None,  # type: ignore[arg-type]
        phone_number="+994500000000",
    )
    db_session.add(incomplete_customer)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    incomplete_user = User(
        username=None,  # type: ignore[arg-type]
        email=f"noname_{uuid.uuid4().hex[:6]}@fraudshield.example.com",
        password_hash=hash_password("ValidPass!2026"),
        role=UserRole.ANALYST,
    )
    db_session.add(incomplete_user)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_unique_constraints_enforced(db_session: Session) -> None:
    """Verify unique constraints on username, email, customer_reference, and rule_code."""
    tag = uuid.uuid4().hex[:8]
    pw_hash = hash_password("StrongPass!2026")

    user1 = User(
        username=f"uniq_{tag}",
        email=f"uniq_{tag}@fraudshield.example.com",
        password_hash=pw_hash,
        role=UserRole.ANALYST,
    )
    db_session.add(user1)
    db_session.flush()

    # Duplicate username
    dup_username = User(
        username=f"uniq_{tag}",
        email=f"other_{tag}@fraudshield.example.com",
        password_hash=pw_hash,
        role=UserRole.ANALYST,
    )
    db_session.add(dup_username)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Duplicate email (re-insert user1 after rollback)
    user1_re = User(
        username=f"uniq_{tag}",
        email=f"uniq_{tag}@fraudshield.example.com",
        password_hash=pw_hash,
        role=UserRole.ANALYST,
    )
    db_session.add(user1_re)
    db_session.flush()

    dup_email = User(
        username=f"different_{tag}",
        email=f"uniq_{tag}@fraudshield.example.com",
        password_hash=pw_hash,
        role=UserRole.ANALYST,
    )
    db_session.add(dup_email)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Duplicate customer_reference
    c1 = _make_customer(db_session, suffix=f"u1_{tag}")
    c2 = Customer(
        customer_reference=c1.customer_reference,
        first_name="Dup",
        last_name="Ref",
        email=f"dup.ref.{tag}@example.test",
        phone_number="+994501234567",
    )
    db_session.add(c2)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Duplicate rule_code
    r1 = FraudRule(
        rule_code=f"RULE_UNIQ_{tag.upper()}",
        rule_name="Rule One",
        description="Test rule description",
        rule_category="VELOCITY",
        default_risk_score=50,
        is_enabled=True,
    )
    db_session.add(r1)
    db_session.flush()

    r2 = FraudRule(
        rule_code=r1.rule_code,
        rule_name="Rule Two",
        description="Duplicate code test",
        rule_category="VELOCITY",
        default_risk_score=60,
        is_enabled=True,
    )
    db_session.add(r2)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_monetary_precision_and_positive_amount_constraint(db_session: Session) -> None:
    """Verify Numeric(18,2) precision and CheckConstraint(amount > 0) on Transaction."""
    customer = _make_customer(db_session)
    account = _make_account(db_session, customer)
    precise_amount = Decimal("98765432109876.54")

    tx = Transaction(
        transaction_reference=f"TX-PREC-{uuid.uuid4().hex[:8]}",
        customer_id=customer.id,
        account_id=account.id,
        amount=precise_amount,
        currency="AZN",
        merchant_name="Precision Test Merchant",
        merchant_category="SOFTWARE",
        transaction_type="CARD_PURCHASE",
        transaction_channel="ONLINE",
        transaction_status="COMPLETED",
        country_code="AZ",
        city="Baku",
        transaction_timestamp=datetime.now(timezone.utc),
    )
    db_session.add(tx)
    db_session.flush()
    db_session.expire_all()

    loaded_tx = db_session.get(Transaction, tx.id)
    assert loaded_tx is not None
    assert isinstance(loaded_tx.amount, Decimal)
    assert loaded_tx.amount == precise_amount

    # Zero and negative amounts must violate amount_positive CheckConstraint
    for invalid_amount in (Decimal("0.00"), Decimal("-10.50")):
        bad_tx = Transaction(
            transaction_reference=f"TX-BAD-{uuid.uuid4().hex[:8]}",
            customer_id=customer.id,
            account_id=account.id,
            amount=invalid_amount,
            currency="AZN",
            merchant_name="Invalid Merchant",
            merchant_category="SOFTWARE",
            transaction_type="CARD_PURCHASE",
            transaction_channel="ONLINE",
            transaction_status="FAILED",
            country_code="AZ",
            city="Baku",
            transaction_timestamp=datetime.now(timezone.utc),
        )
        db_session.add(bad_tx)
        with pytest.raises(IntegrityError):
            db_session.flush()
        db_session.rollback()
