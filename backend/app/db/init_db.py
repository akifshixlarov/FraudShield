"""Reproducible, idempotent synthetic seed data module for FraudShield Phase 1.

Usage:
    python -m app.db.init_db
    python -m app.db.init_db --reset
"""

from __future__ import annotations

import argparse
import logging
import random
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import (
    Account,
    Analyst,
    Beneficiary,
    Card,
    CaseActivity,
    CaseAlertLink,
    CaseAssignmentHistory,
    CaseEvidence,
    CorrelationResult,
    Customer,
    CustomerSecurityEvent,
    CustomerVerification,
    Device,
    FraudAlert,
    FraudCase,
    FraudRule,
    HandoverAlert,
    HandoverCase,
    InvestigationNote,
    LoginEvent,
    RiskAssessment,
    ShiftHandover,
    Transaction,
    User,
    UserRole,
)

logger = logging.getLogger(__name__)

# Fixed namespace and anchor timestamp ensure 100% deterministic seeding across runs.
SEED_NAMESPACE = uuid.UUID("7f3c9c2a-6e1b-4c5d-9a0b-1e2f3a4b5c6d")
BASE_TIME = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)

CURRENCIES = ("AZN", "USD", "EUR")

SYNTHETIC_FIRST_NAMES = (
    "Elvin", "Nigar", "Tural", "Leyla", "Rauf",
    "Sabina", "Orkhan", "Gunel", "Farid", "Aynur",
    "Rashad", "Vusala", "Murad", "Laman", "Samir",
    "Nurlan", "Sevinc", "Emin", "Khadija", "Javid",
)

SYNTHETIC_LAST_NAMES = (
    "Aliyev", "Mammadova", "Huseynov", "Guliyeva", "Hasanov",
    "Karimova", "Ismayilov", "Rzayeva", "Babayev", "Mustafayeva",
    "Suleymanov", "Jafarova", "Novruzov", "Taghiyeva", "Ahmadov",
    "Valiyeva", "Asadov", "Shirinova", "Pashayev", "Gurbanova",
)

LOCATIONS: tuple[tuple[str, str], ...] = (
    ("AZ", "Baku"),
    ("AZ", "Ganja"),
    ("AZ", "Sumqayit"),
    ("TR", "Istanbul"),
    ("DE", "Berlin"),
    ("GB", "London"),
    ("AE", "Dubai"),
    ("US", "New York"),
)

MERCHANTS: tuple[tuple[str, str], ...] = (
    ("Baku Fresh Mart", "GROCERIES"),
    ("Caspian Energy Station", "FUEL"),
    ("CloudSoft Synthetic SaaS", "SOFTWARE"),
    ("EuroTravel Demo Air", "TRAVEL"),
    ("Metro Electronics Hub", "ELECTRONICS"),
    ("Absheron Pharmacy", "HEALTHCARE"),
    ("SilkRoad Dining", "RESTAURANTS"),
    ("Global Wire Clearing", "WIRE_TRANSFER"),
)

FRAUD_RULE_SPECS: tuple[dict[str, object], ...] = (
    # Transaction Fraud Rules (7)
    {
        "rule_code": "TXN_HIGH_AMOUNT_DEVIATION",
        "rule_name": "High Amount Deviation",
        "description": "Flags transactions whose amount significantly exceeds the customer's historical spending baseline.",
        "rule_category": "TRANSACTION",
        "default_risk_score": 75,
        "is_enabled": True,
        "parameters": {"multiplier": 3.0, "min_baseline_count": 3, "fallback_threshold": 5000.0},
    },
    {
        "rule_code": "TXN_VELOCITY",
        "rule_name": "High Transaction Velocity",
        "description": "Flags rapid succession of transactions from the same customer within a short time window.",
        "rule_category": "TRANSACTION",
        "default_risk_score": 70,
        "is_enabled": True,
        "parameters": {"window_minutes": 10, "max_transactions": 5},
    },
    {
        "rule_code": "TXN_CARD_TESTING",
        "rule_name": "Card Testing Pattern",
        "description": "Flags bursts of small-value card or online attempts across multiple merchants or declines.",
        "rule_category": "TRANSACTION",
        "default_risk_score": 80,
        "is_enabled": True,
        "parameters": {
            "window_minutes": 15,
            "max_small_amount": 15.0,
            "min_attempts": 3,
            "min_distinct_merchants": 2,
        },
    },
    {
        "rule_code": "TXN_NEW_BENEFICIARY",
        "rule_name": "Transfer to Newly Added Beneficiary",
        "description": "Flags bank transfers sent to a beneficiary created shortly before the transaction.",
        "rule_category": "TRANSACTION",
        "default_risk_score": 65,
        "is_enabled": True,
        "parameters": {"new_beneficiary_hours": 24, "min_amount": 500.0},
    },
    {
        "rule_code": "TXN_GEO_ANOMALY",
        "rule_name": "Transaction Geographic Anomaly",
        "description": "Flags transactions originating from a country inconsistent with the customer's baseline or impossible travel.",
        "rule_category": "TRANSACTION",
        "default_risk_score": 70,
        "is_enabled": True,
        "parameters": {"lookback_days": 30, "impossible_travel_minutes": 120},
    },
    {
        "rule_code": "TXN_REPEATED_DECLINES",
        "rule_name": "Repeated Transaction Declines",
        "description": "Flags multiple declined or rejected transactions within a short time window.",
        "rule_category": "TRANSACTION",
        "default_risk_score": 65,
        "is_enabled": True,
        "parameters": {"window_minutes": 30, "min_declines": 3},
    },
    {
        "rule_code": "TXN_UNUSUAL_MERCHANT_ACTIVITY",
        "rule_name": "Unusual High-Risk Merchant Activity",
        "description": "Flags high-value transactions at merchant categories rarely used by the customer or flagged as high-risk.",
        "rule_category": "TRANSACTION",
        "default_risk_score": 60,
        "is_enabled": True,
        "parameters": {
            "lookback_days": 30,
            "high_risk_categories": ["WIRE_TRANSFER", "ELECTRONICS", "CRYPTO", "GAMBLING"],
            "min_amount": 1000.0,
        },
    },
    # Account Takeover (ATO) Rules (7)
    {
        "rule_code": "ATO_NEW_DEVICE",
        "rule_name": "Login from New or Untrusted Device",
        "description": "Flags successful authentication from a device marked untrusted or not previously associated with the customer.",
        "rule_category": "ACCOUNT_TAKEOVER",
        "default_risk_score": 70,
        "is_enabled": True,
        "parameters": {"require_trusted": True},
    },
    {
        "rule_code": "ATO_NEW_IP",
        "rule_name": "Login from Unfamiliar IP Address",
        "description": "Flags successful authentication from an IP address not seen in the customer's recent login history.",
        "rule_category": "ACCOUNT_TAKEOVER",
        "default_risk_score": 60,
        "is_enabled": True,
        "parameters": {"lookback_days": 30},
    },
    {
        "rule_code": "ATO_FAILED_LOGIN_BURST",
        "rule_name": "Failed Login Burst",
        "description": "Flags repeated failed or blocked authentication attempts within a short time window.",
        "rule_category": "ACCOUNT_TAKEOVER",
        "default_risk_score": 85,
        "is_enabled": True,
        "parameters": {"window_minutes": 15, "min_failed_attempts": 4},
    },
    {
        "rule_code": "ATO_GEO_ANOMALY",
        "rule_name": "Login Geographic Anomaly",
        "description": "Flags authentication from an unusual country or impossible travel distance between consecutive logins.",
        "rule_category": "ACCOUNT_TAKEOVER",
        "default_risk_score": 85,
        "is_enabled": True,
        "parameters": {"lookback_days": 30, "impossible_travel_minutes": 120},
    },
    {
        "rule_code": "ATO_PASSWORD_CHANGE_ACTIVITY",
        "rule_name": "Suspicious Post-Password-Change Activity",
        "description": "Flags security-sensitive changes such as password or MFA updates followed by high-risk account activity.",
        "rule_category": "ACCOUNT_TAKEOVER",
        "default_risk_score": 80,
        "is_enabled": True,
        "parameters": {"window_minutes": 60, "event_types": ["PASSWORD_CHANGE", "MFA_CHANGE"]},
    },
    {
        "rule_code": "ATO_NEW_BENEFICIARY_AFTER_LOGIN",
        "rule_name": "New Beneficiary Added After Suspicious Login",
        "description": "Flags addition of a new transfer beneficiary shortly after an anomalous or untrusted-device login.",
        "rule_category": "ACCOUNT_TAKEOVER",
        "default_risk_score": 80,
        "is_enabled": True,
        "parameters": {"window_minutes": 60},
    },
    {
        "rule_code": "ATO_HIGH_VALUE_TRANSFER_AFTER_NEW_LOGIN",
        "rule_name": "High-Value Transfer After New Login",
        "description": "Flags high-value outbound transfers initiated shortly after a login from a new device or unfamiliar IP.",
        "rule_category": "ACCOUNT_TAKEOVER",
        "default_risk_score": 90,
        "is_enabled": True,
        "parameters": {"window_minutes": 60, "min_amount": 3000.0},
    },
)


def _det_uuid(entity: str, key: str) -> uuid.UUID:
    """Return a deterministic UUIDv5 for a given entity type and unique key."""
    return uuid.uuid5(SEED_NAMESPACE, f"{entity}:{key}")


def _reset_database(db: Session) -> None:
    """Delete all seeded tables in safe foreign-key order (non-production only)."""
    delete_order = (
        HandoverAlert,
        HandoverCase,
        ShiftHandover,
        CaseActivity,
        CustomerVerification,
        CaseEvidence,
        InvestigationNote,
        CaseAssignmentHistory,
        CaseAlertLink,
        FraudCase,
        FraudAlert,
        RiskAssessment,
        CorrelationResult,
        Transaction,
        CustomerSecurityEvent,
        LoginEvent,
        Card,
        Beneficiary,
        Device,
        Account,
        Customer,
        FraudRule,
        Analyst,
        User,
    )
    for model in delete_order:
        db.execute(delete(model))
    db.flush()


def _seed_users_and_analysts(db: Session) -> tuple[list[User], list[Analyst]]:
    """Seed 1 ADMIN user, 2 ANALYST users, and 2 Analyst profiles."""
    settings = get_settings()
    user_specs = (
        (
            settings.seed_admin_username,
            settings.seed_admin_email,
            settings.seed_admin_password,
            UserRole.ADMIN,
        ),
        (
            settings.seed_analyst1_username,
            settings.seed_analyst1_email,
            settings.seed_analyst1_password,
            UserRole.ANALYST,
        ),
        (
            settings.seed_analyst2_username,
            settings.seed_analyst2_email,
            settings.seed_analyst2_password,
            UserRole.ANALYST,
        ),
    )

    existing_users = {
        u.username: u for u in db.scalars(select(User)).all()
    }
    users: list[User] = []
    for username, email, plain_pw, role in user_specs:
        user = existing_users.get(username)
        if user is None:
            user = User(
                id=_det_uuid("user", username),
                username=username,
                email=email,
                password_hash=hash_password(plain_pw),
                role=role,
                is_active=True,
            )
            db.add(user)
            existing_users[username] = user
        users.append(user)
    db.flush()

    analyst_specs = (
        (users[1], "EMP-ANL-001", "Aysel Mammadova", "Fraud Operations"),
        (users[2], "EMP-ANL-002", "Kamran Aliyev", "Cyber Threat & Risk"),
    )
    existing_analysts = {
        a.employee_code: a for a in db.scalars(select(Analyst)).all()
    }
    analysts: list[Analyst] = []
    for user, emp_code, display_name, department in analyst_specs:
        analyst = existing_analysts.get(emp_code)
        if analyst is None:
            analyst = Analyst(
                id=_det_uuid("analyst", emp_code),
                user_id=user.id,
                employee_code=emp_code,
                display_name=display_name,
                department=department,
                created_at=BASE_TIME,
            )
            db.add(analyst)
            existing_analysts[emp_code] = analyst
        analysts.append(analyst)
    db.flush()
    return users, analysts


def _seed_fraud_rules(db: Session) -> list[FraudRule]:
    """Seed the 14 canonical Phase 2 FraudRule metadata records."""
    canonical_codes = [str(spec["rule_code"]) for spec in FRAUD_RULE_SPECS]
    db.execute(delete(FraudRule).where(FraudRule.rule_code.notin_(canonical_codes)))
    db.flush()

    existing = {r.rule_code: r for r in db.scalars(select(FraudRule)).all()}
    rules: list[FraudRule] = []
    for spec in FRAUD_RULE_SPECS:
        rule_code = str(spec["rule_code"])
        params = dict(spec["parameters"])  # type: ignore[arg-type]
        rule = existing.get(rule_code)
        if rule is None:
            rule = FraudRule(
                id=_det_uuid("fraud_rule", rule_code),
                rule_code=rule_code,
                rule_name=str(spec["rule_name"]),
                description=str(spec["description"]),
                rule_category=str(spec["rule_category"]),
                default_risk_score=int(spec["default_risk_score"]),  # type: ignore[arg-type]
                is_enabled=bool(spec["is_enabled"]),
                parameters=params,
            )
            db.add(rule)
            existing[rule_code] = rule
        elif not rule.parameters:
            rule.parameters = params
        rules.append(rule)
    db.flush()
    return rules


def _seed_customers(db: Session) -> list[Customer]:
    """Seed 20 clearly synthetic customers."""
    existing = {c.customer_reference: c for c in db.scalars(select(Customer)).all()}
    customers: list[Customer] = []
    for idx in range(1, 21):
        ref = f"CUST-{idx:04d}"
        customer = existing.get(ref)
        if customer is None:
            status = "UNDER_REVIEW" if idx == 19 else ("DORMANT" if idx == 20 else "ACTIVE")
            customer = Customer(
                id=_det_uuid("customer", ref),
                customer_reference=ref,
                first_name=SYNTHETIC_FIRST_NAMES[idx - 1],
                last_name=SYNTHETIC_LAST_NAMES[idx - 1],
                email=f"customer{idx:02d}@synthetic.fraudshield.example.com",
                phone_number=f"+99450{1000000 + idx * 137:07d}",
                customer_status=status,
            )
            db.add(customer)
            existing[ref] = customer
        customers.append(customer)
    db.flush()
    return customers


def _seed_accounts(
    db: Session, customers: Sequence[Customer], rng: random.Random
) -> list[Account]:
    """Seed 28 synthetic accounts across AZN, USD, and EUR."""
    existing = {a.account_reference: a for a in db.scalars(select(Account)).all()}
    accounts: list[Account] = []
    account_types = ("CHECKING", "SAVINGS", "MULTI_CURRENCY")

    for idx in range(1, 29):
        ref = f"ACC-{idx:06d}"
        account = existing.get(ref)
        if account is None:
            customer = customers[(idx - 1) % len(customers)]
            currency = CURRENCIES[(idx - 1) % len(CURRENCIES)]
            acc_type = rng.choice(account_types)
            status = "DORMANT" if customer.customer_status == "DORMANT" else "ACTIVE"
            account = Account(
                id=_det_uuid("account", ref),
                customer_id=customer.id,
                account_reference=ref,
                account_type=acc_type,
                currency=currency,
                account_status=status,
            )
            db.add(account)
            existing[ref] = account
        accounts.append(account)
    db.flush()
    return accounts


def _seed_cards(
    db: Session, accounts: Sequence[Account], rng: random.Random
) -> list[Card]:
    """Seed 24 synthetic cards with masked card_reference only (no PAN/CVV/PIN)."""
    existing = {c.card_reference: c for c in db.scalars(select(Card)).all()}
    cards: list[Card] = []
    card_types = ("DEBIT", "CREDIT", "VIRTUAL")

    for idx in range(1, 25):
        ref = f"**** **** **** {1000 + idx:04d}"
        card = existing.get(ref)
        if card is None:
            account = accounts[idx - 1]
            issued_at = BASE_TIME - timedelta(days=rng.randint(60, 720))
            expires_at = issued_at + timedelta(days=365 * 4)
            status = "FROZEN" if idx in (22, 24) else "ACTIVE"
            card = Card(
                id=_det_uuid("card", ref),
                account_id=account.id,
                card_reference=ref,
                card_type=card_types[(idx - 1) % len(card_types)],
                card_status=status,
                issued_at=issued_at,
                expires_at=expires_at,
                created_at=issued_at,
            )
            db.add(card)
            existing[ref] = card
        cards.append(card)
    db.flush()
    return cards


def _seed_devices(
    db: Session, customers: Sequence[Customer], rng: random.Random
) -> list[Device]:
    """Seed 34 synthetic customer devices."""
    existing = {d.device_reference: d for d in db.scalars(select(Device)).all()}
    devices: list[Device] = []
    device_profiles = (
        ("MOBILE", "iOS 18", "Mobile App"),
        ("MOBILE", "Android 15", "Mobile App"),
        ("DESKTOP", "Windows 11", "Chrome 131"),
        ("DESKTOP", "macOS 15", "Safari 18"),
        ("TABLET", "iPadOS 18", "Safari 18"),
    )

    for idx in range(1, 35):
        ref = f"DEV-{idx:06d}"
        device = existing.get(ref)
        if device is None:
            customer = customers[(idx - 1) % len(customers)]
            dev_type, os_name, browser = device_profiles[(idx - 1) % len(device_profiles)]
            first_seen = BASE_TIME - timedelta(days=rng.randint(15, 365))
            last_seen = BASE_TIME - timedelta(hours=rng.randint(1, 240))
            # Secondary devices above 26 are marked untrusted for Phase 2 anomaly demos.
            is_trusted = idx <= 26
            device = Device(
                id=_det_uuid("device", ref),
                customer_id=customer.id,
                device_reference=ref,
                device_type=dev_type,
                operating_system=os_name,
                browser=browser,
                first_seen_at=first_seen,
                last_seen_at=last_seen,
                is_trusted=is_trusted,
            )
            db.add(device)
            existing[ref] = device
        devices.append(device)
    db.flush()
    return devices


def _seed_beneficiaries(
    db: Session, customers: Sequence[Customer], rng: random.Random
) -> list[Beneficiary]:
    """Seed 27 synthetic transfer beneficiaries (24 baseline + 3 Phase 2 ATO/new-beneficiary scenarios)."""
    existing = {b.beneficiary_reference: b for b in db.scalars(select(Beneficiary)).all()}
    beneficiaries: list[Beneficiary] = []
    bank_names = (
        "Caspian Demo Bank",
        "Absheron Synthetic Bank",
        "EuroClear Demo Bank",
        "Atlas Trade Bank",
    )
    country_codes = ("AZ", "AZ", "TR", "DE", "GB", "AE", "US")

    for idx in range(1, 25):
        ref = f"BEN-{idx:06d}"
        beneficiary = existing.get(ref)
        if beneficiary is None:
            customer = customers[(idx - 1) % len(customers)]
            created_at = BASE_TIME - timedelta(days=rng.randint(5, 180))
            beneficiary = Beneficiary(
                id=_det_uuid("beneficiary", ref),
                customer_id=customer.id,
                beneficiary_reference=ref,
                beneficiary_name=f"Synthetic Beneficiary {idx:02d}",
                bank_name=bank_names[(idx - 1) % len(bank_names)],
                country_code=country_codes[(idx - 1) % len(country_codes)],
                is_active=True,
                created_at=created_at,
            )
            db.add(beneficiary)
            existing[ref] = beneficiary
        beneficiaries.append(beneficiary)

    # Phase 2 scenario beneficiaries created shortly before suspicious transfers
    scenario_beneficiaries = (
        (25, 7, "Synthetic New Beneficiary 25", "EuroClear Demo Bank", "DE", BASE_TIME - timedelta(hours=2, minutes=15)),
        (26, 10, "Synthetic New Beneficiary 26", "Atlas Trade Bank", "TR", BASE_TIME - timedelta(hours=1, minutes=20)),
        (27, 8, "Synthetic New Beneficiary 27", "EuroClear Demo Bank", "GB", BASE_TIME - timedelta(hours=4, minutes=10)),
    )
    for idx, cust_idx, name, bank, country, created_at in scenario_beneficiaries:
        ref = f"BEN-{idx:06d}"
        beneficiary = existing.get(ref)
        if beneficiary is None:
            beneficiary = Beneficiary(
                id=_det_uuid("beneficiary", ref),
                customer_id=customers[cust_idx].id,
                beneficiary_reference=ref,
                beneficiary_name=name,
                bank_name=bank,
                country_code=country,
                is_active=True,
                created_at=created_at,
            )
            db.add(beneficiary)
            existing[ref] = beneficiary
        beneficiaries.append(beneficiary)

    db.flush()
    return beneficiaries


def _seed_transactions(
    db: Session,
    customers: Sequence[Customer],
    accounts: Sequence[Account],
    cards: Sequence[Card],
    devices: Sequence[Device],
    beneficiaries: Sequence[Beneficiary],
    rng: random.Random,
) -> list[Transaction]:
    """Seed 140 synthetic transactions including suspicious patterns for Phase 2 demos."""
    existing = {t.transaction_reference: t for t in db.scalars(select(Transaction)).all()}

    accounts_by_customer: dict[uuid.UUID, list[Account]] = {}
    for acc in accounts:
        accounts_by_customer.setdefault(acc.customer_id, []).append(acc)

    cards_by_account: dict[uuid.UUID, list[Card]] = {}
    for card in cards:
        cards_by_account.setdefault(card.account_id, []).append(card)

    devices_by_customer: dict[uuid.UUID, list[Device]] = {}
    for dev in devices:
        devices_by_customer.setdefault(dev.customer_id, []).append(dev)

    beneficiaries_by_customer: dict[uuid.UUID, list[Beneficiary]] = {}
    for ben in beneficiaries:
        beneficiaries_by_customer.setdefault(ben.customer_id, []).append(ben)

    tx_types = ("CARD_PAYMENT", "ONLINE_PAYMENT", "ATM_WITHDRAWAL", "BANK_TRANSFER")
    tx_statuses = ("APPROVED", "APPROVED", "APPROVED", "APPROVED", "DECLINED", "PENDING", "REJECTED")

    # Deterministic Phase 2 suspicious & scenario transactions (135..160).
    suspicious_overrides: dict[int, dict[str, object]] = {
        135: {
            "customer_idx": 0,
            "tx_type": "BANK_TRANSFER",
            "channel": "WEB",
            "status": "APPROVED",
            "amount": Decimal("18500.00"),
            "currency": "USD",
            "country": "AE",
            "city": "Dubai",
            "timestamp": BASE_TIME - timedelta(days=1, hours=9),  # ~03:00 UTC
            "merchant_name": "Global Wire Clearing",
            "merchant_category": "WIRE_TRANSFER",
            "use_untrusted_device": True,
        },
        136: {
            "customer_idx": 1,
            "tx_type": "ONLINE_PAYMENT",
            "channel": "WEB",
            "status": "APPROVED",
            "amount": Decimal("6400.00"),
            "currency": "EUR",
            "country": "US",
            "city": "New York",
            "timestamp": BASE_TIME - timedelta(hours=10),
            "merchant_name": "Metro Electronics Hub",
            "merchant_category": "ELECTRONICS",
            "use_untrusted_device": True,
        },
        137: {
            "customer_idx": 2,
            "tx_type": "CARD_PAYMENT",
            "channel": "POS",
            "status": "DECLINED",
            "amount": Decimal("920.00"),
            "currency": "AZN",
            "country": "TR",
            "city": "Istanbul",
            "timestamp": BASE_TIME - timedelta(hours=6, minutes=3),
            "merchant_name": "EuroTravel Demo Air",
            "merchant_category": "TRAVEL",
            "use_untrusted_device": False,
        },
        138: {
            "customer_idx": 2,
            "tx_type": "CARD_PAYMENT",
            "channel": "POS",
            "status": "DECLINED",
            "amount": Decimal("1450.00"),
            "currency": "AZN",
            "country": "TR",
            "city": "Istanbul",
            "timestamp": BASE_TIME - timedelta(hours=6, minutes=2),
            "merchant_name": "Metro Electronics Hub",
            "merchant_category": "ELECTRONICS",
            "use_untrusted_device": False,
        },
        139: {
            "customer_idx": 2,
            "tx_type": "CARD_PAYMENT",
            "channel": "POS",
            "status": "REJECTED",
            "amount": Decimal("2100.00"),
            "currency": "AZN",
            "country": "TR",
            "city": "Istanbul",
            "timestamp": BASE_TIME - timedelta(hours=6, minutes=1),
            "merchant_name": "Metro Electronics Hub",
            "merchant_category": "ELECTRONICS",
            "use_untrusted_device": False,
        },
        140: {
            "customer_idx": 19,  # Dormant customer
            "tx_type": "BANK_TRANSFER",
            "channel": "MOBILE_APP",
            "status": "PENDING",
            "amount": Decimal("12750.00"),
            "currency": "USD",
            "country": "GB",
            "city": "London",
            "timestamp": BASE_TIME - timedelta(hours=2),
            "merchant_name": "Global Wire Clearing",
            "merchant_category": "WIRE_TRANSFER",
            "use_untrusted_device": False,
        },
        # Velocity burst (141..146) for customer 5 within 7 minutes
        141: {
            "customer_idx": 5,
            "tx_type": "ONLINE_PAYMENT",
            "channel": "WEB",
            "status": "APPROVED",
            "amount": Decimal("120.00"),
            "currency": "AZN",
            "country": "AZ",
            "city": "Baku",
            "timestamp": BASE_TIME - timedelta(hours=7, minutes=10),
            "merchant_name": "Baku Fresh Mart",
            "merchant_category": "GROCERIES",
            "use_untrusted_device": False,
        },
        142: {
            "customer_idx": 5,
            "tx_type": "ONLINE_PAYMENT",
            "channel": "WEB",
            "status": "APPROVED",
            "amount": Decimal("135.00"),
            "currency": "AZN",
            "country": "AZ",
            "city": "Baku",
            "timestamp": BASE_TIME - timedelta(hours=7, minutes=9),
            "merchant_name": "Caspian Energy Station",
            "merchant_category": "FUEL",
            "use_untrusted_device": False,
        },
        143: {
            "customer_idx": 5,
            "tx_type": "ONLINE_PAYMENT",
            "channel": "WEB",
            "status": "APPROVED",
            "amount": Decimal("145.00"),
            "currency": "AZN",
            "country": "AZ",
            "city": "Baku",
            "timestamp": BASE_TIME - timedelta(hours=7, minutes=8),
            "merchant_name": "CloudSoft Synthetic SaaS",
            "merchant_category": "SOFTWARE",
            "use_untrusted_device": False,
        },
        144: {
            "customer_idx": 5,
            "tx_type": "ONLINE_PAYMENT",
            "channel": "WEB",
            "status": "APPROVED",
            "amount": Decimal("160.00"),
            "currency": "AZN",
            "country": "AZ",
            "city": "Baku",
            "timestamp": BASE_TIME - timedelta(hours=7, minutes=7),
            "merchant_name": "Absheron Pharmacy",
            "merchant_category": "HEALTHCARE",
            "use_untrusted_device": False,
        },
        145: {
            "customer_idx": 5,
            "tx_type": "ONLINE_PAYMENT",
            "channel": "WEB",
            "status": "APPROVED",
            "amount": Decimal("175.00"),
            "currency": "AZN",
            "country": "AZ",
            "city": "Baku",
            "timestamp": BASE_TIME - timedelta(hours=7, minutes=6),
            "merchant_name": "SilkRoad Dining",
            "merchant_category": "RESTAURANTS",
            "use_untrusted_device": False,
        },
        146: {
            "customer_idx": 5,
            "tx_type": "ONLINE_PAYMENT",
            "channel": "WEB",
            "status": "APPROVED",
            "amount": Decimal("190.00"),
            "currency": "AZN",
            "country": "AZ",
            "city": "Baku",
            "timestamp": BASE_TIME - timedelta(hours=7, minutes=4),
            "merchant_name": "Metro Electronics Hub",
            "merchant_category": "ELECTRONICS",
            "use_untrusted_device": False,
        },
        # Card testing burst (147..151) for customer 6: small amounts across multiple merchants & declines
        147: {
            "customer_idx": 6,
            "tx_type": "CARD_PAYMENT",
            "channel": "POS",
            "status": "DECLINED",
            "amount": Decimal("1.50"),
            "currency": "USD",
            "country": "AZ",
            "city": "Baku",
            "timestamp": BASE_TIME - timedelta(hours=8, minutes=12),
            "merchant_name": "CloudSoft Synthetic SaaS",
            "merchant_category": "SOFTWARE",
            "use_untrusted_device": False,
        },
        148: {
            "customer_idx": 6,
            "tx_type": "CARD_PAYMENT",
            "channel": "POS",
            "status": "DECLINED",
            "amount": Decimal("2.25"),
            "currency": "USD",
            "country": "AZ",
            "city": "Baku",
            "timestamp": BASE_TIME - timedelta(hours=8, minutes=10),
            "merchant_name": "Baku Fresh Mart",
            "merchant_category": "GROCERIES",
            "use_untrusted_device": False,
        },
        149: {
            "customer_idx": 6,
            "tx_type": "CARD_PAYMENT",
            "channel": "POS",
            "status": "APPROVED",
            "amount": Decimal("3.00"),
            "currency": "USD",
            "country": "AZ",
            "city": "Baku",
            "timestamp": BASE_TIME - timedelta(hours=8, minutes=8),
            "merchant_name": "Absheron Pharmacy",
            "merchant_category": "HEALTHCARE",
            "use_untrusted_device": False,
        },
        150: {
            "customer_idx": 6,
            "tx_type": "CARD_PAYMENT",
            "channel": "POS",
            "status": "DECLINED",
            "amount": Decimal("4.99"),
            "currency": "USD",
            "country": "AZ",
            "city": "Baku",
            "timestamp": BASE_TIME - timedelta(hours=8, minutes=6),
            "merchant_name": "SilkRoad Dining",
            "merchant_category": "RESTAURANTS",
            "use_untrusted_device": False,
        },
        151: {
            "customer_idx": 6,
            "tx_type": "CARD_PAYMENT",
            "channel": "POS",
            "status": "APPROVED",
            "amount": Decimal("1.99"),
            "currency": "USD",
            "country": "AZ",
            "city": "Baku",
            "timestamp": BASE_TIME - timedelta(hours=8, minutes=4),
            "merchant_name": "Caspian Energy Station",
            "merchant_category": "FUEL",
            "use_untrusted_device": False,
        },
        # Suspicious login + new beneficiary transfer (152) for customer 7
        152: {
            "customer_idx": 7,
            "tx_type": "BANK_TRANSFER",
            "channel": "WEB",
            "status": "APPROVED",
            "amount": Decimal("2800.00"),
            "currency": "EUR",
            "country": "DE",
            "city": "Berlin",
            "timestamp": BASE_TIME - timedelta(hours=2, minutes=5),
            "merchant_name": "Global Wire Clearing",
            "merchant_category": "WIRE_TRANSFER",
            "use_untrusted_device": True,
            "beneficiary_ref": "BEN-000025",
        },
        # Suspicious login + new beneficiary + high-value transfer (153) for customer 8
        153: {
            "customer_idx": 8,
            "tx_type": "BANK_TRANSFER",
            "channel": "WEB",
            "status": "APPROVED",
            "amount": Decimal("9500.00"),
            "currency": "USD",
            "country": "GB",
            "city": "London",
            "timestamp": BASE_TIME - timedelta(hours=4, minutes=2),
            "merchant_name": "Global Wire Clearing",
            "merchant_category": "WIRE_TRANSFER",
            "use_untrusted_device": True,
            "beneficiary_ref": "BEN-000027",
        },
        # Unusual high-risk merchant activity (154) for customer 9
        154: {
            "customer_idx": 9,
            "tx_type": "ONLINE_PAYMENT",
            "channel": "WEB",
            "status": "APPROVED",
            "amount": Decimal("4200.00"),
            "currency": "USD",
            "country": "AZ",
            "city": "Baku",
            "timestamp": BASE_TIME - timedelta(hours=12),
            "merchant_name": "CryptoVault Synthetic Exchange",
            "merchant_category": "CRYPTO",
            "use_untrusted_device": False,
        },
        # Post-password-change suspicious transfer (155) for customer 10
        155: {
            "customer_idx": 10,
            "tx_type": "BANK_TRANSFER",
            "channel": "WEB",
            "status": "APPROVED",
            "amount": Decimal("5400.00"),
            "currency": "USD",
            "country": "TR",
            "city": "Istanbul",
            "timestamp": BASE_TIME - timedelta(hours=1, minutes=10),
            "merchant_name": "Global Wire Clearing",
            "merchant_category": "WIRE_TRANSFER",
            "use_untrusted_device": True,
            "beneficiary_ref": "BEN-000026",
        },
        # Normal baseline transactions (156..160)
        156: {
            "customer_idx": 11,
            "tx_type": "CARD_PAYMENT",
            "channel": "POS",
            "status": "APPROVED",
            "amount": Decimal("42.50"),
            "currency": "AZN",
            "country": "AZ",
            "city": "Baku",
            "timestamp": BASE_TIME - timedelta(days=2, hours=3),
            "merchant_name": "Baku Fresh Mart",
            "merchant_category": "GROCERIES",
            "use_untrusted_device": False,
        },
        157: {
            "customer_idx": 12,
            "tx_type": "CARD_PAYMENT",
            "channel": "POS",
            "status": "APPROVED",
            "amount": Decimal("68.00"),
            "currency": "AZN",
            "country": "AZ",
            "city": "Baku",
            "timestamp": BASE_TIME - timedelta(days=3, hours=5),
            "merchant_name": "Caspian Energy Station",
            "merchant_category": "FUEL",
            "use_untrusted_device": False,
        },
        158: {
            "customer_idx": 13,
            "tx_type": "ONLINE_PAYMENT",
            "channel": "MOBILE_APP",
            "status": "APPROVED",
            "amount": Decimal("29.90"),
            "currency": "AZN",
            "country": "AZ",
            "city": "Baku",
            "timestamp": BASE_TIME - timedelta(days=4, hours=2),
            "merchant_name": "Absheron Pharmacy",
            "merchant_category": "HEALTHCARE",
            "use_untrusted_device": False,
        },
        159: {
            "customer_idx": 14,
            "tx_type": "CARD_PAYMENT",
            "channel": "POS",
            "status": "APPROVED",
            "amount": Decimal("85.00"),
            "currency": "AZN",
            "country": "AZ",
            "city": "Ganja",
            "timestamp": BASE_TIME - timedelta(days=5, hours=4),
            "merchant_name": "SilkRoad Dining",
            "merchant_category": "RESTAURANTS",
            "use_untrusted_device": False,
        },
        160: {
            "customer_idx": 15,
            "tx_type": "CARD_PAYMENT",
            "channel": "POS",
            "status": "APPROVED",
            "amount": Decimal("115.00"),
            "currency": "AZN",
            "country": "AZ",
            "city": "Sumqayit",
            "timestamp": BASE_TIME - timedelta(days=6, hours=1),
            "merchant_name": "Baku Fresh Mart",
            "merchant_category": "GROCERIES",
            "use_untrusted_device": False,
        },
    }

    beneficiaries_by_ref = {b.beneficiary_reference: b for b in beneficiaries}

    transactions: list[Transaction] = []
    for idx in range(1, 161):
        ref = f"TXN-{idx:08d}"
        tx = existing.get(ref)
        if tx is None:
            override = suspicious_overrides.get(idx)
            if override is not None:
                customer = customers[int(override["customer_idx"])]  # type: ignore[arg-type]
                cust_accounts = accounts_by_customer[customer.id]
                account = cust_accounts[0]
                cust_cards = cards_by_account.get(account.id, [])
                cust_devices = devices_by_customer.get(customer.id, [])
                cust_bens = beneficiaries_by_customer.get(customer.id, [])

                tx_type = str(override["tx_type"])
                channel = str(override["channel"])
                status = str(override["status"])
                amount = override["amount"]  # type: ignore[assignment]
                currency = str(override["currency"])
                country = str(override["country"])
                city = str(override["city"])
                tx_ts = override["timestamp"]  # type: ignore[assignment]
                merchant_name = str(override["merchant_name"])
                merchant_category = str(override["merchant_category"])

                card_id = cust_cards[0].id if (tx_type == "CARD_PAYMENT" and cust_cards) else None
                ben_ref = override.get("beneficiary_ref")
                if isinstance(ben_ref, str) and ben_ref in beneficiaries_by_ref:
                    ben_id = beneficiaries_by_ref[ben_ref].id
                else:
                    ben_id = cust_bens[0].id if (tx_type == "BANK_TRANSFER" and cust_bens) else None
                untrusted = [d for d in cust_devices if not d.is_trusted]
                if override.get("use_untrusted_device") and untrusted:
                    device_id = untrusted[0].id
                else:
                    device_id = cust_devices[0].id if cust_devices else None
            else:
                customer = customers[(idx - 1) % (len(customers) - 1)]  # Keep dormant customer quiet until #140
                cust_accounts = accounts_by_customer[customer.id]
                account = rng.choice(cust_accounts)
                cust_cards = cards_by_account.get(account.id, [])
                cust_devices = devices_by_customer.get(customer.id, [])
                cust_bens = beneficiaries_by_customer.get(customer.id, [])

                tx_type = tx_types[(idx - 1) % len(tx_types)]
                if tx_type == "CARD_PAYMENT":
                    channel = "POS"
                    card_id = cust_cards[0].id if cust_cards else None
                    ben_id = None
                    device_id = None
                    merchant_name, merchant_category = rng.choice(MERCHANTS[:7])
                elif tx_type == "ONLINE_PAYMENT":
                    channel = rng.choice(("WEB", "MOBILE_APP"))
                    card_id = cust_cards[0].id if cust_cards else None
                    ben_id = None
                    device_id = rng.choice(cust_devices).id if cust_devices else None
                    merchant_name, merchant_category = rng.choice(MERCHANTS[:7])
                elif tx_type == "ATM_WITHDRAWAL":
                    channel = "ATM"
                    card_id = cust_cards[0].id if cust_cards else None
                    ben_id = None
                    device_id = None
                    merchant_name, merchant_category = ("Baku ATM Network", "ATM_CASH")
                else:  # BANK_TRANSFER
                    channel = rng.choice(("WEB", "MOBILE_APP", "SWIFT"))
                    card_id = None
                    ben_id = rng.choice(cust_bens).id if cust_bens else None
                    device_id = rng.choice(cust_devices).id if cust_devices else None
                    merchant_name, merchant_category = MERCHANTS[7]

                status = rng.choice(tx_statuses)
                amount = Decimal(f"{rng.uniform(8.50, 950.00):.2f}")
                currency = account.currency
                country, city = LOCATIONS[rng.randint(0, 4)]
                tx_ts = BASE_TIME - timedelta(
                    days=rng.randint(0, 28),
                    hours=rng.randint(0, 23),
                    minutes=rng.randint(0, 59),
                )

            tx = Transaction(
                id=_det_uuid("transaction", ref),
                transaction_reference=ref,
                customer_id=customer.id,
                account_id=account.id,
                card_id=card_id,
                beneficiary_id=ben_id,
                device_id=device_id,
                amount=amount,  # type: ignore[arg-type]
                currency=currency,
                merchant_name=merchant_name,
                merchant_category=merchant_category,
                transaction_type=tx_type,
                transaction_channel=channel,
                transaction_status=status,
                country_code=country,
                city=city,
                transaction_timestamp=tx_ts,  # type: ignore[arg-type]
                created_at=tx_ts,  # type: ignore[arg-type]
            )
            db.add(tx)
            existing[ref] = tx
        transactions.append(tx)
    db.flush()
    return transactions


def _seed_login_events(
    db: Session,
    customers: Sequence[Customer],
    devices: Sequence[Device],
    rng: random.Random,
) -> list[LoginEvent]:
    """Seed 120 synthetic login events including brute-force and impossible-travel bursts."""
    existing_by_id = {le.id: le for le in db.scalars(select(LoginEvent)).all()}

    devices_by_customer: dict[uuid.UUID, list[Device]] = {}
    for dev in devices:
        devices_by_customer.setdefault(dev.customer_id, []).append(dev)

    auth_methods = ("PASSWORD_MFA", "BIOMETRIC", "PASSKEY", "PASSWORD")
    auth_statuses = ("SUCCESS", "SUCCESS", "SUCCESS", "SUCCESS", "FAILED", "BLOCKED")

    # 8 deterministic suspicious login events (brute-force burst + impossible travel).
    suspicious_logins: dict[int, dict[str, object]] = {
        113: {
            "customer_idx": 3,
            "ip": "203.0.113.45",
            "country": "GB",
            "city": "London",
            "method": "PASSWORD",
            "status": "FAILED",
            "ts": BASE_TIME - timedelta(hours=5, minutes=10),
        },
        114: {
            "customer_idx": 3,
            "ip": "203.0.113.45",
            "country": "GB",
            "city": "London",
            "method": "PASSWORD",
            "status": "FAILED",
            "ts": BASE_TIME - timedelta(hours=5, minutes=9),
        },
        115: {
            "customer_idx": 3,
            "ip": "203.0.113.45",
            "country": "GB",
            "city": "London",
            "method": "PASSWORD",
            "status": "FAILED",
            "ts": BASE_TIME - timedelta(hours=5, minutes=8),
        },
        116: {
            "customer_idx": 3,
            "ip": "203.0.113.45",
            "country": "GB",
            "city": "London",
            "method": "PASSWORD",
            "status": "FAILED",
            "ts": BASE_TIME - timedelta(hours=5, minutes=7),
        },
        117: {
            "customer_idx": 3,
            "ip": "203.0.113.45",
            "country": "GB",
            "city": "London",
            "method": "PASSWORD",
            "status": "BLOCKED",
            "ts": BASE_TIME - timedelta(hours=5, minutes=6),
        },
        118: {
            "customer_idx": 4,
            "ip": "198.51.100.12",
            "country": "AZ",
            "city": "Baku",
            "method": "BIOMETRIC",
            "status": "SUCCESS",
            "ts": BASE_TIME - timedelta(hours=3, minutes=20),
        },
        119: {
            "customer_idx": 4,
            "ip": "192.0.2.88",
            "country": "US",
            "city": "New York",
            "method": "PASSWORD",
            "status": "SUCCESS",
            "ts": BASE_TIME - timedelta(hours=3, minutes=0),
        },
        120: {
            "customer_idx": 0,
            "ip": "192.0.2.99",
            "country": "AE",
            "city": "Dubai",
            "method": "PASSWORD",
            "status": "SUCCESS",
            "ts": BASE_TIME - timedelta(days=1, hours=9, minutes=15),
        },
        # Phase 2 ATO scenarios (121..126)
        121: {
            "customer_idx": 7,
            "ip": "192.0.2.150",
            "country": "DE",
            "city": "Berlin",
            "method": "PASSWORD",
            "status": "SUCCESS",
            "ts": BASE_TIME - timedelta(hours=2, minutes=25),
            "use_untrusted_device": True,
        },
        122: {
            "customer_idx": 8,
            "ip": "203.0.113.180",
            "country": "GB",
            "city": "London",
            "method": "PASSWORD",
            "status": "SUCCESS",
            "ts": BASE_TIME - timedelta(hours=4, minutes=20),
            "use_untrusted_device": True,
        },
        123: {
            "customer_idx": 10,
            "ip": "192.0.2.201",
            "country": "TR",
            "city": "Istanbul",
            "method": "PASSWORD",
            "status": "SUCCESS",
            "ts": BASE_TIME - timedelta(hours=1, minutes=35),
            "use_untrusted_device": True,
        },
        124: {
            "customer_idx": 11,
            "ip": "198.51.100.44",
            "country": "AZ",
            "city": "Baku",
            "method": "BIOMETRIC",
            "status": "SUCCESS",
            "ts": BASE_TIME - timedelta(days=2, hours=4),
        },
        125: {
            "customer_idx": 12,
            "ip": "198.51.100.55",
            "country": "AZ",
            "city": "Baku",
            "method": "PASSKEY",
            "status": "SUCCESS",
            "ts": BASE_TIME - timedelta(days=3, hours=6),
        },
        126: {
            "customer_idx": 13,
            "ip": "203.0.113.210",
            "country": "DE",
            "city": "Berlin",
            "method": "PASSWORD_MFA",
            "status": "SUCCESS",
            "ts": BASE_TIME - timedelta(hours=14),
        },
    }

    login_events: list[LoginEvent] = []
    for idx in range(1, 127):
        override = suspicious_logins.get(idx)
        if override is not None:
            customer = customers[int(override["customer_idx"])]  # type: ignore[arg-type]
            cust_devices = devices_by_customer.get(customer.id, [])
            untrusted = [d for d in cust_devices if not d.is_trusted]
            if (idx in (119, 120) or override.get("use_untrusted_device")) and untrusted:
                device_id = untrusted[0].id
            elif idx in range(113, 118):
                device_id = None
            else:
                device_id = cust_devices[0].id if cust_devices else None
            ip_address = str(override["ip"])
            country = str(override["country"])
            city = str(override["city"])
            method = str(override["method"])
            status = str(override["status"])
            event_ts = override["ts"]  # type: ignore[assignment]
        else:
            customer = customers[(idx - 1) % len(customers)]
            cust_devices = devices_by_customer.get(customer.id, [])
            device_id = rng.choice(cust_devices).id if cust_devices else None
            # Use RFC 5737 TEST-NET ranges for clearly synthetic IP addresses.
            ip_address = f"198.51.100.{10 + ((idx * 7) % 230)}"
            country, city = LOCATIONS[rng.randint(0, 4)]
            method = rng.choice(auth_methods)
            status = rng.choice(auth_statuses)
            event_ts = BASE_TIME - timedelta(
                days=rng.randint(0, 28),
                hours=rng.randint(0, 23),
                minutes=rng.randint(0, 59),
                seconds=idx % 60,
            )

        event_id = _det_uuid("login_event", f"{idx:04d}")
        event = existing_by_id.get(event_id)
        if event is None:
            event = LoginEvent(
                id=event_id,
                customer_id=customer.id,
                device_id=device_id,
                ip_address=ip_address,
                country_code=country,
                city=city,
                authentication_method=method,
                authentication_status=status,
                event_timestamp=event_ts,  # type: ignore[arg-type]
                created_at=event_ts,  # type: ignore[arg-type]
            )
            db.add(event)
            existing_by_id[event_id] = event
        login_events.append(event)
    db.flush()
    return login_events


def _seed_security_events(
    db: Session,
    customers: Sequence[Customer],
    devices: Sequence[Device],
) -> list[CustomerSecurityEvent]:
    """Seed deterministic Phase 2 customer security events (password/MFA changes)."""
    existing_by_id = {se.id: se for se in db.scalars(select(CustomerSecurityEvent)).all()}

    devices_by_customer: dict[uuid.UUID, list[Device]] = {}
    for dev in devices:
        devices_by_customer.setdefault(dev.customer_id, []).append(dev)

    specs: tuple[dict[str, object], ...] = (
        {
            "key": "SEC-0001",
            "customer_idx": 10,
            "ip": "192.0.2.201",
            "country": "TR",
            "city": "Istanbul",
            "event_type": "PASSWORD_CHANGE",
            "ts": BASE_TIME - timedelta(hours=1, minutes=30),
            "use_untrusted_device": True,
        },
        {
            "key": "SEC-0002",
            "customer_idx": 10,
            "ip": "192.0.2.201",
            "country": "TR",
            "city": "Istanbul",
            "event_type": "MFA_CHANGE",
            "ts": BASE_TIME - timedelta(hours=1, minutes=25),
            "use_untrusted_device": True,
        },
        {
            "key": "SEC-0003",
            "customer_idx": 0,
            "ip": "192.0.2.99",
            "country": "AE",
            "city": "Dubai",
            "event_type": "PASSWORD_CHANGE",
            "ts": BASE_TIME - timedelta(days=1, hours=9, minutes=10),
            "use_untrusted_device": True,
        },
        {
            "key": "SEC-0004",
            "customer_idx": 7,
            "ip": "192.0.2.150",
            "country": "DE",
            "city": "Berlin",
            "event_type": "PASSWORD_CHANGE",
            "ts": BASE_TIME - timedelta(hours=2, minutes=20),
            "use_untrusted_device": True,
        },
        {
            "key": "SEC-0005",
            "customer_idx": 11,
            "ip": "198.51.100.44",
            "country": "AZ",
            "city": "Baku",
            "event_type": "PASSWORD_CHANGE",
            "ts": BASE_TIME - timedelta(days=15),
            "use_untrusted_device": False,
        },
        {
            "key": "SEC-0006",
            "customer_idx": 12,
            "ip": "198.51.100.55",
            "country": "AZ",
            "city": "Baku",
            "event_type": "MFA_CHANGE",
            "ts": BASE_TIME - timedelta(days=20),
            "use_untrusted_device": False,
        },
    )

    events: list[CustomerSecurityEvent] = []
    for spec in specs:
        event_id = _det_uuid("security_event", str(spec["key"]))
        event = existing_by_id.get(event_id)
        if event is None:
            customer = customers[int(spec["customer_idx"])]  # type: ignore[arg-type]
            cust_devices = devices_by_customer.get(customer.id, [])
            untrusted = [d for d in cust_devices if not d.is_trusted]
            if spec.get("use_untrusted_device") and untrusted:
                device_id = untrusted[0].id
            else:
                device_id = cust_devices[0].id if cust_devices else None
            event_ts = spec["ts"]  # type: ignore[assignment]
            event = CustomerSecurityEvent(
                id=event_id,
                customer_id=customer.id,
                device_id=device_id,
                ip_address=str(spec["ip"]),
                country_code=str(spec["country"]),
                city=str(spec["city"]),
                event_type=str(spec["event_type"]),
                event_timestamp=event_ts,  # type: ignore[arg-type]
                created_at=event_ts,  # type: ignore[arg-type]
            )
            db.add(event)
            existing_by_id[event_id] = event
        events.append(event)
    db.flush()
    return events


def _seed_demo_workflows(
    db: Session,
    users: Sequence[User],
    customers: Sequence[Customer],
    transactions: Sequence[Transaction],
) -> None:
    """Seed deterministic Phase 3-6 demo records (risk assessments, alerts, cases, handovers)."""
    analyst1 = users[1]
    analyst2 = users[2]

    # 1. Deterministic RiskAssessments (Scenarios 4, 3/6, and 5)
    existing_ra = {ra.id: ra for ra in db.scalars(select(RiskAssessment)).all()}
    ra_specs: tuple[dict[str, object], ...] = (
        {
            "key": "RA-DEMO-001",
            "customer_idx": 0,
            "score": 86,
            "level": "CRITICAL",
            "rules": [
                "TXN_HIGH_AMOUNT_DEVIATION",
                "TXN_GEO_ANOMALY",
                "ATO_PASSWORD_CHANGE_ACTIVITY",
            ],
            "contributions": [
                {"rule_code": "TXN_HIGH_AMOUNT_DEVIATION", "category": "TRANSACTION", "weight": 75, "contribution": 42},
                {"rule_code": "TXN_GEO_ANOMALY", "category": "TRANSACTION", "weight": 70, "contribution": 19},
                {"rule_code": "ATO_PASSWORD_CHANGE_ACTIVITY", "category": "ATO", "weight": 70, "contribution": 10},
            ],
            "corr_bonus": 15,
            "explanation": "High-value USD 18,500 wire transfer from Dubai on an untrusted device shortly after a password change.",
            "ts": BASE_TIME - timedelta(hours=8),
        },
        {
            "key": "RA-DEMO-002",
            "customer_idx": 10,
            "score": 88,
            "level": "CRITICAL",
            "rules": [
                "ATO_NEW_DEVICE",
                "ATO_NEW_IP",
                "ATO_FAILED_LOGIN_BURST",
                "ATO_PASSWORD_CHANGE_ACTIVITY",
            ],
            "contributions": [
                {"rule_code": "ATO_FAILED_LOGIN_BURST", "category": "ATO", "weight": 80, "contribution": 38},
                {"rule_code": "ATO_NEW_DEVICE", "category": "ATO", "weight": 70, "contribution": 18},
                {"rule_code": "ATO_PASSWORD_CHANGE_ACTIVITY", "category": "ATO", "weight": 70, "contribution": 12},
            ],
            "corr_bonus": 20,
            "explanation": "Account takeover sequence: failed login burst followed by untrusted Istanbul login, password change, and MFA change.",
            "ts": BASE_TIME - timedelta(hours=1, minutes=20),
        },
        {
            "key": "RA-DEMO-003",
            "customer_idx": 1,
            "score": 64,
            "level": "HIGH",
            "rules": ["TXN_HIGH_AMOUNT_DEVIATION", "TXN_GEO_ANOMALY"],
            "contributions": [
                {"rule_code": "TXN_HIGH_AMOUNT_DEVIATION", "category": "TRANSACTION", "weight": 75, "contribution": 44},
                {"rule_code": "TXN_GEO_ANOMALY", "category": "TRANSACTION", "weight": 70, "contribution": 20},
            ],
            "corr_bonus": 0,
            "explanation": "Elevated EUR 6,400 electronics purchase in New York deviating from historical Baku baseline.",
            "ts": BASE_TIME - timedelta(hours=9),
        },
    )
    risk_assessments: dict[str, RiskAssessment] = {}
    for spec in ra_specs:
        ra_id = _det_uuid("risk_assessment", str(spec["key"]))
        ra = existing_ra.get(ra_id)
        if ra is None:
            cust = customers[int(spec["customer_idx"])]  # type: ignore[arg-type]
            ra_ts = spec["ts"]  # type: ignore[assignment]
            ra = RiskAssessment(
                id=ra_id,
                customer_id=cust.id,
                overall_score=int(spec["score"]),  # type: ignore[arg-type]
                risk_level=str(spec["level"]),
                contributing_rule_codes=list(spec["rules"]),  # type: ignore[arg-type]
                rule_contributions=list(spec["contributions"]),  # type: ignore[arg-type]
                correlation_contribution=int(spec["corr_bonus"]),  # type: ignore[arg-type]
                correlation_ids=[],
                explanation=str(spec["explanation"]),
                evaluated_at=ra_ts,  # type: ignore[arg-type]
                created_at=ra_ts,  # type: ignore[arg-type]
            )
            db.add(ra)
            existing_ra[ra_id] = ra
        risk_assessments[str(spec["key"])] = ra
    db.flush()

    # 2. Deterministic FraudAlerts (idempotent by dedup_key / deterministic UUID)
    existing_alerts = {a.dedup_key: a for a in db.scalars(select(FraudAlert)).all()}
    alert_specs: tuple[dict[str, object], ...] = (
        {
            "dedup_key": "DEMO-ALERT-SCENARIO-4-WIRE",
            "customer_idx": 0,
            "ra_key": "RA-DEMO-001",
            "tx_ids": [str(transactions[134].id)],
            "rules": ["TXN_HIGH_AMOUNT_DEVIATION", "TXN_GEO_ANOMALY", "ATO_PASSWORD_CHANGE_ACTIVITY"],
            "score": 86,
            "level": "CRITICAL",
            "priority": "CRITICAL",
            "status": "ACKNOWLEDGED",
            "title": "Critical High-Value Wire After Password Change (CUST-0001)",
            "description": "USD 18,500.00 wire transfer to Global Wire Clearing from Dubai on untrusted device after password change.",
            "evidence": {"transaction_reference": transactions[134].transaction_reference, "amount": "18500.00", "currency": "USD", "city": "Dubai"},
            "ack_by": analyst1.id,
            "ack_at": BASE_TIME - timedelta(hours=7, minutes=30),
            "res_by": None,
            "res_at": None,
            "res_note": None,
        },
        {
            "dedup_key": "DEMO-ALERT-SCENARIO-3-ATO",
            "customer_idx": 10,
            "ra_key": "RA-DEMO-002",
            "tx_ids": [],
            "rules": ["ATO_NEW_DEVICE", "ATO_NEW_IP", "ATO_FAILED_LOGIN_BURST", "ATO_PASSWORD_CHANGE_ACTIVITY"],
            "score": 88,
            "level": "CRITICAL",
            "priority": "CRITICAL",
            "status": "NEW",
            "title": "Suspected Account Takeover Sequence (CUST-0011)",
            "description": "Untrusted Istanbul login (192.0.2.201) followed by PASSWORD_CHANGE and MFA_CHANGE within 10 minutes.",
            "evidence": {"ip_address": "192.0.2.201", "country": "TR", "city": "Istanbul", "security_events": ["PASSWORD_CHANGE", "MFA_CHANGE"]},
            "ack_by": None,
            "ack_at": None,
            "res_by": None,
            "res_at": None,
            "res_note": None,
        },
        {
            "dedup_key": "DEMO-ALERT-SCENARIO-5-FP",
            "customer_idx": 1,
            "ra_key": "RA-DEMO-003",
            "tx_ids": [str(transactions[135].id)],
            "rules": ["TXN_HIGH_AMOUNT_DEVIATION", "TXN_GEO_ANOMALY"],
            "score": 64,
            "level": "HIGH",
            "priority": "HIGH",
            "status": "RESOLVED",
            "title": "Out-of-Region Electronics Purchase (CUST-0002)",
            "description": "EUR 6,400.00 online payment at Metro Electronics Hub from New York.",
            "evidence": {"transaction_reference": transactions[135].transaction_reference, "amount": "6400.00", "currency": "EUR", "city": "New York"},
            "ack_by": analyst1.id,
            "ack_at": BASE_TIME - timedelta(hours=8, minutes=30),
            "res_by": analyst1.id,
            "res_at": BASE_TIME - timedelta(hours=3),
            "res_note": "False positive confirmed via customer verification call.",
        },
    )
    alerts: dict[str, FraudAlert] = {}
    for spec in alert_specs:
        dkey = str(spec["dedup_key"])
        alert = existing_alerts.get(dkey)
        if alert is None:
            cust = customers[int(spec["customer_idx"])]  # type: ignore[arg-type]
            ra = risk_assessments[str(spec["ra_key"])]
            alert = FraudAlert(
                id=_det_uuid("fraud_alert", dkey),
                customer_id=cust.id,
                risk_assessment_id=ra.id,
                dedup_key=dkey,
                related_transaction_ids=list(spec["tx_ids"]),  # type: ignore[arg-type]
                related_rule_codes=list(spec["rules"]),  # type: ignore[arg-type]
                risk_score=int(spec["score"]),  # type: ignore[arg-type]
                risk_level=str(spec["level"]),
                priority=str(spec["priority"]),
                status=str(spec["status"]),
                title=str(spec["title"]),
                description=str(spec["description"]),
                evidence=dict(spec["evidence"]),  # type: ignore[arg-type]
                acknowledged_by=spec["ack_by"],  # type: ignore[arg-type]
                acknowledged_at=spec["ack_at"],  # type: ignore[arg-type]
                resolved_by=spec["res_by"],  # type: ignore[arg-type]
                resolved_at=spec["res_at"],  # type: ignore[arg-type]
                resolution_note=spec["res_note"],  # type: ignore[arg-type]
            )
            db.add(alert)
            existing_alerts[dkey] = alert
        alerts[dkey] = alert
    db.flush()

    # 3. Deterministic FraudCases (Scenario 4: IN_PROGRESS; Scenario 5: RESOLVED FALSE_POSITIVE)
    existing_cases = {c.case_reference: c for c in db.scalars(select(FraudCase)).all()}
    case1_ref = "CASE-2026-0001"
    case1 = existing_cases.get(case1_ref)
    if case1 is None:
        alert1 = alerts["DEMO-ALERT-SCENARIO-4-WIRE"]
        case1 = FraudCase(
            id=_det_uuid("fraud_case", case1_ref),
            case_reference=case1_ref,
            customer_id=customers[0].id,
            primary_alert_id=alert1.id,
            assigned_analyst_id=analyst1.id,
            created_by=analyst1.id,
            title="High-Value Cross-Border Wire After Password Change (CUST-0001)",
            description="Investigating USD 18,500 wire transfer from Dubai on untrusted device following a password reset.",
            priority="CRITICAL",
            status="IN_PROGRESS",
        )
        db.add(case1)
        db.flush()
        db.add(CaseAlertLink(id=_det_uuid("case_alert_link", f"{case1_ref}:1"), case_id=case1.id, alert_id=alert1.id, linked_at=BASE_TIME - timedelta(hours=7)))
        db.add(InvestigationNote(
            id=_det_uuid("investigation_note", f"{case1_ref}:1"),
            case_id=case1.id,
            author_id=analyst1.id,
            category="INITIAL_REVIEW",
            content="Confirmed password change occurred 10 minutes prior to USD 18,500 wire transfer from Dubai.",
            created_at=BASE_TIME - timedelta(hours=6, minutes=45),
        ))
        db.add(CustomerVerification(
            id=_det_uuid("customer_verification", f"{case1_ref}:1"),
            case_id=case1.id,
            customer_id=customers[0].id,
            initiated_by=analyst1.id,
            verification_method="SIMULATED_PHONE_CALL",
            verification_status="PENDING",
            outcome="PENDING",
            analyst_notes="Outbound verification call attempted; awaiting customer callback.",
            initiated_at=BASE_TIME - timedelta(hours=6),
        ))
        db.add(CaseActivity(
            id=_det_uuid("case_activity", f"{case1_ref}:1"),
            case_id=case1.id,
            actor_id=analyst1.id,
            activity_type="CASE_CREATED",
            description="Case opened from critical alert DEMO-ALERT-SCENARIO-4-WIRE.",
            details={"alert_id": str(alert1.id)},
            created_at=BASE_TIME - timedelta(hours=7),
        ))

    case2_ref = "CASE-2026-0002"
    case2 = existing_cases.get(case2_ref)
    if case2 is None:
        alert3 = alerts["DEMO-ALERT-SCENARIO-5-FP"]
        case2 = FraudCase(
            id=_det_uuid("fraud_case", case2_ref),
            case_reference=case2_ref,
            customer_id=customers[1].id,
            primary_alert_id=alert3.id,
            assigned_analyst_id=analyst1.id,
            created_by=analyst1.id,
            title="False-Positive Review: New York Electronics Purchase (CUST-0002)",
            description="EUR 6,400.00 Metro Electronics Hub payment flagged by amount deviation and geo anomaly rules.",
            priority="HIGH",
            status="RESOLVED",
            resolution_outcome="FALSE_POSITIVE",
            resolution_explanation="Customer confirmed via simulated phone verification that the New York purchase was authorized during business travel.",
            resolved_by=analyst1.id,
            resolved_at=BASE_TIME - timedelta(hours=3),
        )
        db.add(case2)
        db.flush()
        db.add(CaseAlertLink(id=_det_uuid("case_alert_link", f"{case2_ref}:1"), case_id=case2.id, alert_id=alert3.id, linked_at=BASE_TIME - timedelta(hours=8)))
        db.add(InvestigationNote(
            id=_det_uuid("investigation_note", f"{case2_ref}:1"),
            case_id=case2.id,
            author_id=analyst1.id,
            category="FINAL_DECISION",
            content="Customer verified travel itinerary and EUR 6,400.00 electronics purchase. Closing as FALSE_POSITIVE.",
            created_at=BASE_TIME - timedelta(hours=3, minutes=5),
        ))
        db.add(CustomerVerification(
            id=_det_uuid("customer_verification", f"{case2_ref}:1"),
            case_id=case2.id,
            customer_id=customers[1].id,
            initiated_by=analyst1.id,
            verification_method="SIMULATED_PHONE_CALL",
            verification_status="COMPLETED",
            outcome="CONFIRMED_LEGITIMATE",
            analyst_notes="Customer confirmed cardholder presence and purchase amount.",
            initiated_at=BASE_TIME - timedelta(hours=4),
            completed_at=BASE_TIME - timedelta(hours=3, minutes=15),
        ))
        db.add(CaseActivity(
            id=_det_uuid("case_activity", f"{case2_ref}:1"),
            case_id=case2.id,
            actor_id=analyst1.id,
            activity_type="CASE_RESOLVED",
            description="Case resolved as FALSE_POSITIVE after customer confirmation.",
            details={"resolution_outcome": "FALSE_POSITIVE"},
            created_at=BASE_TIME - timedelta(hours=3),
        ))
    db.flush()

    # 4. Deterministic ShiftHandover (Scenario 6)
    existing_handovers = {
        h.handover_reference: h for h in db.scalars(select(ShiftHandover)).all()
    }
    hnd_ref = "HND-2026-0001"
    if hnd_ref not in existing_handovers:
        handover = ShiftHandover(
            id=_det_uuid("shift_handover", hnd_ref),
            handover_reference=hnd_ref,
            outgoing_analyst_id=analyst1.id,
            incoming_analyst_id=analyst2.id,
            shift_start=BASE_TIME - timedelta(hours=8),
            shift_end=BASE_TIME,
            summary="Day shift summary: 1 critical ATO alert (CUST-0011) awaiting triage, 1 in-progress high-value wire case (CASE-2026-0001), and 1 false-positive case (CASE-2026-0002) resolved.",
            critical_incidents_summary="CUST-0011 shows active ATO indicators (Istanbul IP 192.0.2.201, password + MFA change). CUST-0001 USD 18,500 wire remains under verification.",
            outstanding_actions="1) Triage NEW critical alert for CUST-0011 and lock account if unauthorized. 2) Follow up on pending callback for CASE-2026-0001.",
            important_note_ids=[str(_det_uuid("investigation_note", f"{case1_ref}:1"))],
            created_at=BASE_TIME,
        )
        db.add(handover)
        db.flush()
        db.add(HandoverAlert(
            id=_det_uuid("handover_alert", f"{hnd_ref}:1"),
            handover_id=handover.id,
            alert_id=alerts["DEMO-ALERT-SCENARIO-3-ATO"].id,
        ))
        db.add(HandoverAlert(
            id=_det_uuid("handover_alert", f"{hnd_ref}:2"),
            handover_id=handover.id,
            alert_id=alerts["DEMO-ALERT-SCENARIO-4-WIRE"].id,
        ))
        db.add(HandoverCase(
            id=_det_uuid("handover_case", f"{hnd_ref}:1"),
            handover_id=handover.id,
            case_id=case1.id,
        ))
        db.flush()


def seed_database(db: Session, reset: bool = False) -> dict[str, int]:
    """Seed deterministic, synthetic Phase 1 data into the database.

    Args:
        db: Active SQLAlchemy Session.
        reset: If True (non-production only), deletes existing records in safe
            FK order before seeding.

    Returns:
        Dictionary of total record counts per entity table.
    """
    settings = get_settings()
    if reset and settings.environment.lower() == "production":
        raise RuntimeError("Database reset is forbidden when environment is 'production'.")

    if reset:
        logger.warning("Resetting database tables before seeding (environment=%s).", settings.environment)
        _reset_database(db)

    rng = random.Random(42)

    users, _analysts = _seed_users_and_analysts(db)
    _seed_fraud_rules(db)
    customers = _seed_customers(db)
    accounts = _seed_accounts(db, customers, rng)
    cards = _seed_cards(db, accounts, rng)
    devices = _seed_devices(db, customers, rng)
    beneficiaries = _seed_beneficiaries(db, customers, rng)
    transactions = _seed_transactions(db, customers, accounts, cards, devices, beneficiaries, rng)
    _seed_login_events(db, customers, devices, rng)
    _seed_security_events(db, customers, devices)
    _seed_demo_workflows(db, users, customers, transactions)

    db.commit()

    counts = {
        "users": db.scalar(select(func.count()).select_from(User)) or 0,
        "analysts": db.scalar(select(func.count()).select_from(Analyst)) or 0,
        "customers": db.scalar(select(func.count()).select_from(Customer)) or 0,
        "accounts": db.scalar(select(func.count()).select_from(Account)) or 0,
        "cards": db.scalar(select(func.count()).select_from(Card)) or 0,
        "devices": db.scalar(select(func.count()).select_from(Device)) or 0,
        "beneficiaries": db.scalar(select(func.count()).select_from(Beneficiary)) or 0,
        "transactions": db.scalar(select(func.count()).select_from(Transaction)) or 0,
        "login_events": db.scalar(select(func.count()).select_from(LoginEvent)) or 0,
        "customer_security_events": db.scalar(select(func.count()).select_from(CustomerSecurityEvent)) or 0,
        "fraud_rules": db.scalar(select(func.count()).select_from(FraudRule)) or 0,
    }
    return counts


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for seeding the FraudShield database."""
    parser = argparse.ArgumentParser(
        description="Seed FraudShield database with deterministic synthetic Phase 1 data."
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete existing records in safe FK order before seeding (dev/test only).",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    with SessionLocal() as db:
        try:
            counts = seed_database(db, reset=args.reset)
        except Exception:
            db.rollback()
            raise

    summary = ", ".join(f"{k}={v}" for k, v in counts.items())
    logger.info("Seed complete: %s", summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
