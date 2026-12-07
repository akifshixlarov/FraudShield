"""Unit and SQLite-backed tests for Phase 4 CaseService, InvestigationService, and VerificationService."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

import app.models  # noqa: F401 - register all ORM models on Base.metadata
from app.cases import (
    CaseNotFoundError,
    CasePermissionError,
    CaseValidationError,
    DuplicateCaseForAlertError,
    InvalidCaseTransitionError,
    InvalidVerificationStateError,
    VerificationNotFoundError,
)
from app.cases.case_service import CaseService
from app.cases.investigation_service import InvestigationService
from app.cases.verification_service import VerificationService
from app.db.base import Base
from app.models.account import Account
from app.models.customer import Customer
from app.models.fraud_alert import FraudAlert
from app.models.fraud_case import CaseAssignmentHistory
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
    """Bypass PostgreSQL Alembic migrations for isolated SQLite Phase 4 unit tests."""
    return None


@pytest.fixture()
def sqlite_db() -> Generator[Session, None, None]:
    """Provide an isolated in-memory SQLite session with all ORM tables created."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def _create_user(
    db: Session,
    *,
    role: UserRole = UserRole.ANALYST,
    is_active: bool = True,
    tag: str = "u",
) -> User:
    uid = uuid.uuid4().hex[:8]
    user = User(
        username=f"{tag}_{uid}",
        email=f"{tag}_{uid}@example.test",
        password_hash="hashed_secret_not_used",
        role=role,
        is_active=is_active,
    )
    db.add(user)
    db.flush()
    return user


def _create_customer(db: Session, tag: str = "c") -> Customer:
    uid = uuid.uuid4().hex[:8]
    customer = Customer(
        customer_reference=f"CUST-P4-{tag}-{uid}",
        first_name="Case",
        last_name="Tester",
        email=f"case-{tag}-{uid}@example.test",
        phone_number="+994501112233",
        customer_status="ACTIVE",
    )
    db.add(customer)
    db.flush()
    return customer


def _create_alert(
    db: Session,
    customer: Customer,
    *,
    priority: str = "HIGH",
    risk_score: int = 82,
    risk_level: str = "HIGH",
    title: str = "Suspicious ATO + Transfer",
) -> FraudAlert:
    alert = FraudAlert(
        customer_id=customer.id,
        dedup_key=f"dedup-{uuid.uuid4().hex[:12]}",
        related_transaction_ids=[],
        related_rule_codes=["ATO_NEW_DEVICE", "TXN_HIGH_AMOUNT"],
        risk_score=risk_score,
        risk_level=risk_level,
        priority=priority,
        status="NEW",
        title=title,
        description="Automated high-risk alert for Phase 4 case testing.",
        evidence={"source": "unit_test"},
    )
    db.add(alert)
    db.flush()
    return alert


def _create_transaction(db: Session, customer: Customer) -> Transaction:
    uid = uuid.uuid4().hex[:8]
    account = Account(
        customer_id=customer.id,
        account_reference=f"ACC-P4-{uid}",
        account_type="CHECKING",
        currency="USD",
        account_status="ACTIVE",
    )
    db.add(account)
    db.flush()

    txn = Transaction(
        transaction_reference=f"TXN-P4-{uid}",
        customer_id=customer.id,
        account_id=account.id,
        amount=Decimal("2450.00"),
        currency="USD",
        merchant_name="Wire Transfer",
        merchant_category="TRANSFERS",
        transaction_type="TRANSFER",
        transaction_channel="ONLINE",
        transaction_status="COMPLETED",
        country_code="GB",
        city="London",
        transaction_timestamp=NOW,
    )
    db.add(txn)
    db.flush()
    return txn


def _create_login_event(db: Session, customer: Customer) -> LoginEvent:
    login = LoginEvent(
        customer_id=customer.id,
        ip_address="203.0.113.42",
        country_code="GB",
        city="London",
        authentication_method="PASSWORD",
        authentication_status="SUCCESS",
        event_timestamp=NOW,
    )
    db.add(login)
    db.flush()
    return login


# ---------------------------------------------------------------------------
# CaseService tests
# ---------------------------------------------------------------------------


def test_create_case_from_alert_and_duplicate_prevention(sqlite_db: Session) -> None:
    svc = CaseService()
    analyst = _create_user(sqlite_db, role=UserRole.ANALYST, tag="analyst")
    customer = _create_customer(sqlite_db, "dup")
    alert = _create_alert(sqlite_db, customer, priority="CRITICAL")

    case = svc.create_case_from_alert(
        sqlite_db,
        alert_id=alert.id,
        actor=analyst,
        assigned_analyst_id=analyst.id,
    )

    assert case.case_reference.startswith("CASE-")
    assert case.customer_id == customer.id
    assert case.primary_alert_id == alert.id
    assert case.assigned_analyst_id == analyst.id
    assert case.created_by == analyst.id
    assert case.priority == "CRITICAL"
    assert case.status == "OPEN"

    history = list(
        sqlite_db.scalars(
            select(CaseAssignmentHistory).where(CaseAssignmentHistory.case_id == case.id)
        ).all()
    )
    assert len(history) == 1
    assert history[0].previous_analyst_id is None
    assert history[0].assigned_analyst_id == analyst.id

    with pytest.raises(DuplicateCaseForAlertError):
        svc.create_case_from_alert(sqlite_db, alert_id=alert.id, actor=analyst)

    with pytest.raises(CaseNotFoundError):
        svc.create_case_from_alert(sqlite_db, alert_id=uuid.uuid4(), actor=analyst)


def test_case_assignment_self_claim_and_admin_reassignment(sqlite_db: Session) -> None:
    svc = CaseService()
    admin = _create_user(sqlite_db, role=UserRole.ADMIN, tag="admin")
    analyst1 = _create_user(sqlite_db, role=UserRole.ANALYST, tag="a1")
    analyst2 = _create_user(sqlite_db, role=UserRole.ANALYST, tag="a2")
    inactive_analyst = _create_user(
        sqlite_db, role=UserRole.ANALYST, is_active=False, tag="inactive"
    )
    customer = _create_customer(sqlite_db, "assign")
    alert = _create_alert(sqlite_db, customer)

    case = svc.create_case_from_alert(sqlite_db, alert_id=alert.id, actor=admin)
    assert case.assigned_analyst_id is None

    # Analyst cannot assign an unassigned case to someone else
    with pytest.raises(CasePermissionError):
        svc.assign_case(
            sqlite_db,
            case_id=case.id,
            actor=analyst1,
            assigned_analyst_id=analyst2.id,
        )

    # Analyst1 can self-claim unassigned case
    claimed = svc.assign_case(
        sqlite_db,
        case_id=case.id,
        actor=analyst1,
        assigned_analyst_id=analyst1.id,
        reason="Claiming from queue",
    )
    assert claimed.assigned_analyst_id == analyst1.id

    # Analyst1 cannot reassign an already-assigned case (even to self or another)
    with pytest.raises(CasePermissionError):
        svc.assign_case(
            sqlite_db,
            case_id=case.id,
            actor=analyst1,
            assigned_analyst_id=analyst2.id,
        )

    # Admin cannot assign to inactive analyst
    with pytest.raises(CaseValidationError):
        svc.assign_case(
            sqlite_db,
            case_id=case.id,
            actor=admin,
            assigned_analyst_id=inactive_analyst.id,
        )

    # Admin can reassign to analyst2 and audit history records previous & new
    reassigned = svc.assign_case(
        sqlite_db,
        case_id=case.id,
        actor=admin,
        assigned_analyst_id=analyst2.id,
        reason="Workload balancing",
    )
    assert reassigned.assigned_analyst_id == analyst2.id

    history = list(
        sqlite_db.scalars(
            select(CaseAssignmentHistory)
            .where(CaseAssignmentHistory.case_id == case.id)
            .order_by(CaseAssignmentHistory.assigned_at.asc())
        ).all()
    )
    assert len(history) == 2
    assert history[0].previous_analyst_id is None
    assert history[0].assigned_analyst_id == analyst1.id
    assert history[1].previous_analyst_id == analyst1.id
    assert history[1].assigned_analyst_id == analyst2.id
    assert history[1].assigned_by == admin.id
    assert history[1].reason == "Workload balancing"


def test_status_transitions_and_resolution_closure(sqlite_db: Session) -> None:
    svc = CaseService()
    analyst = _create_user(sqlite_db, role=UserRole.ANALYST, tag="trans")
    customer = _create_customer(sqlite_db, "trans")
    alert = _create_alert(sqlite_db, customer)

    case = svc.create_case_from_alert(
        sqlite_db, alert_id=alert.id, actor=analyst, assigned_analyst_id=analyst.id
    )

    # Invalid transitions from OPEN
    with pytest.raises(InvalidCaseTransitionError):
        svc.transition_status(sqlite_db, case_id=case.id, actor=analyst, new_status="RESOLVED")
    with pytest.raises(InvalidCaseTransitionError):
        svc.transition_status(sqlite_db, case_id=case.id, actor=analyst, new_status="CLOSED")
    with pytest.raises(InvalidCaseTransitionError):
        svc.resolve_case(
            sqlite_db,
            case_id=case.id,
            actor=analyst,
            resolution_outcome="FRAUD_CONFIRMED",
            resolution_explanation="Cannot resolve while still OPEN.",
        )

    # Valid lifecycle: OPEN -> IN_PROGRESS -> PENDING_CUSTOMER -> ESCALATED -> IN_PROGRESS
    case = svc.transition_status(sqlite_db, case_id=case.id, actor=analyst, new_status="IN_PROGRESS")
    assert case.status == "IN_PROGRESS"

    # Cannot transition directly to RESOLVED without resolution_outcome
    with pytest.raises(InvalidCaseTransitionError):
        svc.transition_status(sqlite_db, case_id=case.id, actor=analyst, new_status="RESOLVED")

    case = svc.transition_status(
        sqlite_db, case_id=case.id, actor=analyst, new_status="PENDING_CUSTOMER"
    )
    case = svc.transition_status(sqlite_db, case_id=case.id, actor=analyst, new_status="ESCALATED")
    case = svc.transition_status(sqlite_db, case_id=case.id, actor=analyst, new_status="IN_PROGRESS")

    # Resolution validation
    with pytest.raises(CaseValidationError):
        svc.resolve_case(
            sqlite_db,
            case_id=case.id,
            actor=analyst,
            resolution_outcome="INVALID_OUTCOME",
            resolution_explanation="Valid explanation text.",
        )
    with pytest.raises(CaseValidationError):
        svc.resolve_case(
            sqlite_db,
            case_id=case.id,
            actor=analyst,
            resolution_outcome="FRAUD_CONFIRMED",
            resolution_explanation="   ",
        )

    resolved = svc.resolve_case(
        sqlite_db,
        case_id=case.id,
        actor=analyst,
        resolution_outcome="FRAUD_CONFIRMED",
        resolution_explanation="Customer confirmed unauthorized transfer from new device.",
    )
    assert resolved.status == "RESOLVED"
    assert resolved.resolution_outcome == "FRAUD_CONFIRMED"
    assert resolved.resolved_by == analyst.id
    assert resolved.resolved_at is not None
    assert resolved.closed_at is None

    # RESOLVED -> CLOSED
    closed = svc.transition_status(sqlite_db, case_id=case.id, actor=analyst, new_status="CLOSED")
    assert closed.status == "CLOSED"
    assert closed.closed_at is not None

    # CLOSED is terminal
    with pytest.raises(InvalidCaseTransitionError):
        svc.transition_status(sqlite_db, case_id=case.id, actor=analyst, new_status="IN_PROGRESS")
    with pytest.raises(InvalidCaseTransitionError):
        svc.update_case(sqlite_db, case_id=case.id, actor=analyst, title="Should fail")


def test_list_cases_filtering_search_pagination_and_idor(sqlite_db: Session) -> None:
    svc = CaseService()
    admin = _create_user(sqlite_db, role=UserRole.ADMIN, tag="admin")
    analyst1 = _create_user(sqlite_db, role=UserRole.ANALYST, tag="a1")
    analyst2 = _create_user(sqlite_db, role=UserRole.ANALYST, tag="a2")

    cust1 = _create_customer(sqlite_db, "c1")
    cust2 = _create_customer(sqlite_db, "c2")

    alert1 = _create_alert(sqlite_db, cust1, priority="CRITICAL")
    alert2 = _create_alert(sqlite_db, cust2, priority="MEDIUM")
    alert3 = _create_alert(sqlite_db, cust1, priority="LOW")

    c1 = svc.create_case_from_alert(
        sqlite_db, alert_id=alert1.id, actor=admin, assigned_analyst_id=analyst1.id
    )
    c2 = svc.create_case_from_alert(
        sqlite_db, alert_id=alert2.id, actor=admin, assigned_analyst_id=analyst2.id
    )
    c3 = svc.create_case_from_alert(sqlite_db, alert_id=alert3.id, actor=admin)  # unassigned

    # IDOR scoping: analyst1 sees c1 (own) + c3 (unassigned), not c2
    a1_items, a1_total = svc.list_cases(sqlite_db, actor=analyst1)
    assert a1_total == 2
    assert {item.id for item in a1_items} == {c1.id, c3.id}

    # analyst2 sees c2 + c3, not c1
    a2_items, a2_total = svc.list_cases(sqlite_db, actor=analyst2)
    assert a2_total == 2
    assert {item.id for item in a2_items} == {c2.id, c3.id}

    # admin sees all 3, and can paginate
    page1, total_all = svc.list_cases(sqlite_db, actor=admin, limit=2, offset=0)
    page2, _ = svc.list_cases(sqlite_db, actor=admin, limit=2, offset=2)
    assert total_all == 3
    assert len(page1) == 2
    assert len(page2) == 1
    assert {x.id for x in page1 + page2} == {c1.id, c2.id, c3.id}

    # Filter by priority and search by case_reference & customer UUID
    crit_items, crit_total = svc.list_cases(sqlite_db, actor=admin, priority="CRITICAL")
    assert crit_total == 1
    assert crit_items[0].id == c1.id

    ref_items, ref_total = svc.list_cases(sqlite_db, actor=admin, search=c2.case_reference)
    assert ref_total == 1
    assert ref_items[0].id == c2.id

    cust_items, cust_total = svc.list_cases(sqlite_db, actor=admin, search=str(cust1.id))
    assert cust_total == 2
    assert {x.id for x in cust_items} == {c1.id, c3.id}


# ---------------------------------------------------------------------------
# InvestigationService tests
# ---------------------------------------------------------------------------


def test_investigation_notes_evidence_timeline_and_closed_rejection(sqlite_db: Session) -> None:
    case_svc = CaseService()
    inv_svc = InvestigationService()
    admin = _create_user(sqlite_db, role=UserRole.ADMIN, tag="admin")
    analyst = _create_user(sqlite_db, role=UserRole.ANALYST, tag="inv")

    cust1 = _create_customer(sqlite_db, "inv1")
    cust2 = _create_customer(sqlite_db, "inv2")
    alert1 = _create_alert(sqlite_db, cust1)
    txn_cust1 = _create_transaction(sqlite_db, cust1)
    login_cust1 = _create_login_event(sqlite_db, cust1)
    txn_cust2 = _create_transaction(sqlite_db, cust2)

    case = case_svc.create_case_from_alert(
        sqlite_db, alert_id=alert1.id, actor=analyst, assigned_analyst_id=analyst.id
    )

    # Append-only notes preserve previous notes
    n1 = inv_svc.add_note(
        sqlite_db,
        case_id=case.id,
        actor=analyst,
        category="INITIAL_REVIEW",
        content="Reviewed initial ATO alert.",
    )
    n2 = inv_svc.add_note(
        sqlite_db,
        case_id=case.id,
        actor=admin,
        category="ESCALATION",
        content="Confirmed high-value transfer pattern.",
    )
    notes, notes_total = inv_svc.list_notes(sqlite_db, case_id=case.id, actor=analyst)
    assert notes_total == 2
    assert [n.id for n in notes] == [n1.id, n2.id]
    assert notes[0].content == "Reviewed initial ATO alert."
    assert notes[1].content == "Confirmed high-value transfer pattern."

    # Evidence linking validates customer ownership
    e1 = inv_svc.add_evidence(
        sqlite_db,
        case_id=case.id,
        actor=analyst,
        evidence_type="TRANSACTION",
        reference_id=str(txn_cust1.id),
        summary="High-value transfer after new login",
    )
    e2 = inv_svc.add_evidence(
        sqlite_db,
        case_id=case.id,
        actor=analyst,
        evidence_type="LOGIN_EVENT",
        reference_id=str(login_cust1.id),
        summary="Suspicious login from London",
    )
    ev_items, ev_total = inv_svc.list_evidence(sqlite_db, case_id=case.id, actor=analyst)
    assert ev_total == 2
    assert [e.id for e in ev_items] == [e1.id, e2.id]

    # Cross-customer evidence is rejected
    with pytest.raises(CaseValidationError):
        inv_svc.add_evidence(
            sqlite_db,
            case_id=case.id,
            actor=analyst,
            evidence_type="TRANSACTION",
            reference_id=str(txn_cust2.id),
            summary="Wrong customer transaction",
        )

    # Timeline chronological ordering & actor attribution
    timeline, tl_total = inv_svc.get_timeline(sqlite_db, case_id=case.id, actor=analyst)
    assert tl_total >= 6
    types = [entry.activity_type for entry in timeline]
    assert "CASE_CREATED" in types
    assert "ANALYST_ASSIGNED" in types
    assert "NOTE_ADDED" in types
    assert "EVIDENCE_LINKED" in types
    note_activities = {e.details["note_id"]: e.actor_id for e in timeline if e.activity_type == "NOTE_ADDED"}
    assert note_activities[str(n1.id)] == analyst.id
    assert note_activities[str(n2.id)] == admin.id

    # Verify chronological timestamps are non-decreasing
    timestamps = [entry.created_at for entry in timeline]
    assert timestamps == sorted(timestamps)

    # Move case to CLOSED and verify mutations are rejected
    case_svc.transition_status(sqlite_db, case_id=case.id, actor=analyst, new_status="IN_PROGRESS")
    case_svc.resolve_case(
        sqlite_db,
        case_id=case.id,
        actor=analyst,
        resolution_outcome="FRAUD_CONFIRMED",
        resolution_explanation="Closing case after investigation.",
        close_immediately=True,
    )

    with pytest.raises(InvalidCaseTransitionError):
        inv_svc.add_note(
            sqlite_db,
            case_id=case.id,
            actor=analyst,
            category="FINAL_DECISION",
            content="Late note",
        )
    with pytest.raises(InvalidCaseTransitionError):
        inv_svc.add_evidence(
            sqlite_db,
            case_id=case.id,
            actor=analyst,
            evidence_type="DETECTION_RESULT",
            reference_id="DET-999",
            summary="Late evidence",
        )


# ---------------------------------------------------------------------------
# VerificationService tests
# ---------------------------------------------------------------------------


def test_verification_lifecycle_outcomes_and_case_status_sync(sqlite_db: Session) -> None:
    case_svc = CaseService()
    inv_svc = InvestigationService()
    ver_svc = VerificationService()

    analyst = _create_user(sqlite_db, role=UserRole.ANALYST, tag="ver")
    customer = _create_customer(sqlite_db, "ver")
    alert = _create_alert(sqlite_db, customer)

    case = case_svc.create_case_from_alert(
        sqlite_db, alert_id=alert.id, actor=analyst, assigned_analyst_id=analyst.id
    )
    case_svc.transition_status(sqlite_db, case_id=case.id, actor=analyst, new_status="IN_PROGRESS")

    # Invalid method rejected
    with pytest.raises(CaseValidationError):
        ver_svc.initiate_verification(
            sqlite_db,
            case_id=case.id,
            actor=analyst,
            verification_method="REAL_SMS",
        )

    # 1. Initiate SIMULATED_PHONE_CALL and complete as CUSTOMER_UNREACHABLE with update_case_status=True
    v1 = ver_svc.initiate_verification(
        sqlite_db,
        case_id=case.id,
        actor=analyst,
        verification_method="SIMULATED_PHONE_CALL",
        analyst_notes="Calling customer on registered number.",
    )
    assert v1.verification_status == "PENDING"
    assert v1.outcome == "PENDING"

    # Reject invalid outcome ('PENDING')
    with pytest.raises(CaseValidationError):
        ver_svc.complete_verification(
            sqlite_db,
            case_id=case.id,
            verification_id=v1.id,
            actor=analyst,
            outcome="PENDING",
        )

    v1_done = ver_svc.complete_verification(
        sqlite_db,
        case_id=case.id,
        verification_id=v1.id,
        actor=analyst,
        outcome="CUSTOMER_UNREACHABLE",
        analyst_notes="No answer after 3 rings.",
        update_case_status=True,
    )
    assert v1_done.verification_status == "COMPLETED"
    assert v1_done.outcome == "CUSTOMER_UNREACHABLE"
    assert v1_done.completed_at is not None
    assert case.status == "PENDING_CUSTOMER"

    # Reject double completion
    with pytest.raises(InvalidVerificationStateError):
        ver_svc.complete_verification(
            sqlite_db,
            case_id=case.id,
            verification_id=v1.id,
            actor=analyst,
            outcome="CONFIRMED_LEGITIMATE",
        )

    # 2. Initiate SIMULATED_EMAIL and complete as CONFIRMED_LEGITIMATE -> moves PENDING_CUSTOMER back to IN_PROGRESS
    v2 = ver_svc.initiate_verification(
        sqlite_db,
        case_id=case.id,
        actor=analyst,
        verification_method="SIMULATED_EMAIL",
    )
    v2_done = ver_svc.complete_verification(
        sqlite_db,
        case_id=case.id,
        verification_id=v2.id,
        actor=analyst,
        outcome="CONFIRMED_LEGITIMATE",
        update_case_status=True,
    )
    assert v2_done.outcome == "CONFIRMED_LEGITIMATE"
    assert case.status == "IN_PROGRESS"

    # 3. Initiate SIMULATED_IN_APP_CONFIRMATION and complete as CONFIRMED_FRAUD
    v3 = ver_svc.initiate_verification(
        sqlite_db,
        case_id=case.id,
        actor=analyst,
        verification_method="SIMULATED_IN_APP_CONFIRMATION",
    )
    v3_done = ver_svc.complete_verification(
        sqlite_db,
        case_id=case.id,
        verification_id=v3.id,
        actor=analyst,
        outcome="CONFIRMED_FRAUD",
        update_case_status=False,
    )
    assert v3_done.outcome == "CONFIRMED_FRAUD"

    # Missing verification raises VerificationNotFoundError
    with pytest.raises(VerificationNotFoundError):
        ver_svc.complete_verification(
            sqlite_db,
            case_id=case.id,
            verification_id=uuid.uuid4(),
            actor=analyst,
            outcome="CONFIRMED_FRAUD",
        )

    # Timeline entries recorded for initiation and completion
    timeline, _ = inv_svc.get_timeline(sqlite_db, case_id=case.id, actor=analyst)
    activity_types = [e.activity_type for e in timeline]
    assert activity_types.count("VERIFICATION_INITIATED") == 3
    assert activity_types.count("VERIFICATION_COMPLETED") == 3
    assert "STATUS_CHANGED" in activity_types
