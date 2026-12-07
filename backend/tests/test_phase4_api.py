"""API integration, RBAC, and IDOR tests for Phase 4 endpoints (/api/v1/cases/*)."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import datetime, timezone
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
        username="admin_p4",
        email="admin_p4@example.test",
        password_hash="hashed",
        role=UserRole.ADMIN,
        is_active=True,
    )
    analyst1 = User(
        username="analyst1_p4",
        email="analyst1_p4@example.test",
        password_hash="hashed",
        role=UserRole.ANALYST,
        is_active=True,
    )
    analyst2 = User(
        username="analyst2_p4",
        email="analyst2_p4@example.test",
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
def client_as(
    sqlite_session: Session,
) -> Generator[callable, None, None]:
    """Return a context manager factory that authenticates TestClient as a given User."""
    from contextlib import contextmanager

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


def _seed_alert_and_txn(db: Session, tag: str = "s1") -> tuple[Customer, FraudAlert, Transaction]:
    uid = uuid.uuid4().hex[:8]
    customer = Customer(
        customer_reference=f"CUST-API4-{tag}-{uid}",
        first_name="Jane",
        last_name="Doe",
        email=f"jane-{tag}-{uid}@example.test",
        phone_number="+994501112233",
        customer_status="ACTIVE",
    )
    db.add(customer)
    db.flush()

    account = Account(
        customer_id=customer.id,
        account_reference=f"ACC-API4-{tag}-{uid}",
        account_type="CHECKING",
        currency="USD",
        account_status="ACTIVE",
    )
    db.add(account)
    db.flush()

    txn = Transaction(
        transaction_reference=f"TXN-API4-{tag}-{uid}",
        customer_id=customer.id,
        account_id=account.id,
        amount=Decimal("4100.00"),
        currency="USD",
        merchant_name="Crypto Exchange",
        merchant_category="FINANCIAL",
        transaction_type="TRANSFER",
        transaction_channel="ONLINE",
        transaction_status="COMPLETED",
        country_code="DE",
        city="Berlin",
        transaction_timestamp=NOW,
    )
    db.add(txn)
    db.flush()

    alert = FraudAlert(
        customer_id=customer.id,
        dedup_key=f"dedup-api4-{uid}",
        related_transaction_ids=[str(txn.id)],
        related_rule_codes=["ATO_NEW_DEVICE", "TXN_HIGH_AMOUNT"],
        risk_score=88,
        risk_level="CRITICAL",
        priority="CRITICAL",
        status="NEW",
        title="Critical ATO Transfer Alert",
        description="New device login followed by high-value transfer.",
        evidence={"transaction_id": str(txn.id)},
    )
    db.add(alert)
    db.commit()
    db.refresh(customer)
    db.refresh(alert)
    db.refresh(txn)
    return customer, alert, txn


def test_unauthenticated_requests_return_401(client_as) -> None:
    fake_id = uuid.uuid4()
    with client_as(None) as unauth_client:
        assert unauth_client.get("/api/v1/cases").status_code == 401
        assert (
            unauth_client.post("/api/v1/cases", json={"alert_id": str(fake_id)}).status_code == 401
        )
        assert unauth_client.get(f"/api/v1/cases/{fake_id}").status_code == 401
        assert (
            unauth_client.post(
                f"/api/v1/cases/{fake_id}/notes",
                json={"category": "INITIAL_REVIEW", "content": "x"},
            ).status_code
            == 401
        )
        assert (
            unauth_client.post(
                f"/api/v1/cases/{fake_id}/verifications",
                json={"verification_method": "SIMULATED_PHONE_CALL"},
            ).status_code
            == 401
        )


def test_full_case_workflow_all_15_endpoints(
    sqlite_session: Session,
    users: dict[str, User],
    client_as,
) -> None:
    customer, alert, txn = _seed_alert_and_txn(sqlite_session, "wf")
    analyst1 = users["analyst1"]
    admin = users["admin"]

    with client_as(analyst1) as analyst1_client:
        # 1. POST /api/v1/cases
        create_resp = analyst1_client.post(
            "/api/v1/cases",
            json={
                "alert_id": str(alert.id),
                "title": "API Workflow Case",
                "assigned_analyst_id": str(analyst1.id),
            },
        )
        assert create_resp.status_code == 201
        case_data = create_resp.json()
        case_id = case_data["id"]
        assert case_data["status"] == "OPEN"
        assert case_data["assigned_analyst_id"] == str(analyst1.id)

        # 2. GET /api/v1/cases
        list_resp = analyst1_client.get("/api/v1/cases", params={"priority": "CRITICAL"})
        assert list_resp.status_code == 200
        assert list_resp.json()["total"] == 1
        assert list_resp.json()["items"][0]["id"] == case_id

        # 3. GET /api/v1/cases/{case_id}
        get_resp = analyst1_client.get(f"/api/v1/cases/{case_id}")
        assert get_resp.status_code == 200
        assert get_resp.json()["case_reference"] == case_data["case_reference"]

        # 4. PATCH /api/v1/cases/{case_id}
        patch_resp = analyst1_client.patch(
            f"/api/v1/cases/{case_id}",
            json={"title": "Updated API Workflow Case", "priority": "HIGH"},
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["title"] == "Updated API Workflow Case"
        assert patch_resp.json()["priority"] == "HIGH"

    # 5. POST /api/v1/cases/{case_id}/assign (admin reassigns to analyst1 with reason)
    with client_as(admin) as admin_client:
        assign_resp = admin_client.post(
            f"/api/v1/cases/{case_id}/assign",
            json={"assigned_analyst_id": str(analyst1.id), "reason": "Confirmed owner"},
        )
        assert assign_resp.status_code == 200
        assert assign_resp.json()["assigned_analyst_id"] == str(analyst1.id)

    with client_as(analyst1) as analyst1_client:
        # 6. POST /api/v1/cases/{case_id}/status
        status_resp = analyst1_client.post(
            f"/api/v1/cases/{case_id}/status",
            json={"status": "IN_PROGRESS", "reason": "Starting investigation"},
        )
        assert status_resp.status_code == 200
        assert status_resp.json()["status"] == "IN_PROGRESS"

        # 8. POST /api/v1/cases/{case_id}/notes
        note_resp = analyst1_client.post(
            f"/api/v1/cases/{case_id}/notes",
            json={"category": "INITIAL_REVIEW", "content": "Checking device and IP telemetry."},
        )
        assert note_resp.status_code == 201
        assert note_resp.json()["category"] == "INITIAL_REVIEW"

        # 9. GET /api/v1/cases/{case_id}/notes
        notes_list = analyst1_client.get(f"/api/v1/cases/{case_id}/notes")
        assert notes_list.status_code == 200
        assert notes_list.json()["total"] == 1

        # 10. POST /api/v1/cases/{case_id}/evidence
        ev_resp = analyst1_client.post(
            f"/api/v1/cases/{case_id}/evidence",
            json={
                "evidence_type": "TRANSACTION",
                "reference_id": str(txn.id),
                "summary": "High-value Berlin transfer",
            },
        )
        assert ev_resp.status_code == 201
        assert ev_resp.json()["reference_id"] == str(txn.id)

        # 11. GET /api/v1/cases/{case_id}/evidence
        ev_list = analyst1_client.get(f"/api/v1/cases/{case_id}/evidence")
        assert ev_list.status_code == 200
        assert ev_list.json()["total"] == 1

        # 13. POST /api/v1/cases/{case_id}/verifications
        ver_init = analyst1_client.post(
            f"/api/v1/cases/{case_id}/verifications",
            json={
                "verification_method": "SIMULATED_PHONE_CALL",
                "analyst_notes": "Calling customer",
            },
        )
        assert ver_init.status_code == 201
        verification_id = ver_init.json()["id"]
        assert ver_init.json()["verification_status"] == "PENDING"

        # 14. GET /api/v1/cases/{case_id}/verifications
        ver_list = analyst1_client.get(f"/api/v1/cases/{case_id}/verifications")
        assert ver_list.status_code == 200
        assert ver_list.json()["total"] == 1

        # 15. POST /api/v1/cases/{case_id}/verifications/{verification_id}/complete
        ver_complete = analyst1_client.post(
            f"/api/v1/cases/{case_id}/verifications/{verification_id}/complete",
            json={
                "outcome": "CONFIRMED_FRAUD",
                "analyst_notes": "Customer denied initiating transfer",
                "update_case_status": False,
            },
        )
        assert ver_complete.status_code == 200
        assert ver_complete.json()["verification_status"] == "COMPLETED"
        assert ver_complete.json()["outcome"] == "CONFIRMED_FRAUD"

        # 7. POST /api/v1/cases/{case_id}/resolve
        resolve_resp = analyst1_client.post(
            f"/api/v1/cases/{case_id}/resolve",
            json={
                "resolution_outcome": "FRAUD_CONFIRMED",
                "resolution_explanation": "Confirmed unauthorized transfer via simulated call.",
                "close_immediately": True,
            },
        )
        assert resolve_resp.status_code == 200
        assert resolve_resp.json()["status"] == "CLOSED"
        assert resolve_resp.json()["resolution_outcome"] == "FRAUD_CONFIRMED"

        # 12. GET /api/v1/cases/{case_id}/timeline
        timeline_resp = analyst1_client.get(f"/api/v1/cases/{case_id}/timeline")
        assert timeline_resp.status_code == 200
        timeline_items = timeline_resp.json()["items"]
        activities = [item["activity_type"] for item in timeline_items]
        timestamps = [item["created_at"] for item in timeline_items]
        assert timestamps == sorted(timestamps)
        assert "CASE_CREATED" in activities
        assert "ANALYST_ASSIGNED" in activities
        assert "NOTE_ADDED" in activities
        assert "EVIDENCE_LINKED" in activities
        assert "VERIFICATION_INITIATED" in activities
        assert "VERIFICATION_COMPLETED" in activities
        assert "CASE_RESOLVED" in activities
        assert "CASE_CLOSED" in activities


def test_idor_protection_and_admin_override(
    sqlite_session: Session,
    users: dict[str, User],
    client_as,
) -> None:
    _, alert, txn = _seed_alert_and_txn(sqlite_session, "idor")
    analyst1 = users["analyst1"]
    analyst2 = users["analyst2"]
    admin = users["admin"]

    # Analyst 1 creates and owns the case and initiates a verification
    with client_as(analyst1) as analyst1_client:
        create_resp = analyst1_client.post(
            "/api/v1/cases",
            json={"alert_id": str(alert.id), "assigned_analyst_id": str(analyst1.id)},
        )
        assert create_resp.status_code == 201
        case_id = create_resp.json()["id"]

        ver_resp = analyst1_client.post(
            f"/api/v1/cases/{case_id}/verifications",
            json={"verification_method": "SIMULATED_EMAIL"},
        )
        assert ver_resp.status_code == 201
        verification_id = ver_resp.json()["id"]

    # Analyst 2 sees 0 cases in list and receives 403 on all case-scoped endpoints
    with client_as(analyst2) as analyst2_client:
        a2_list = analyst2_client.get("/api/v1/cases")
        assert a2_list.status_code == 200
        assert a2_list.json()["total"] == 0

        assert analyst2_client.get(f"/api/v1/cases/{case_id}").status_code == 403
        assert (
            analyst2_client.patch(f"/api/v1/cases/{case_id}", json={"title": "Hijack"}).status_code
            == 403
        )
        assert (
            analyst2_client.post(
                f"/api/v1/cases/{case_id}/assign",
                json={"assigned_analyst_id": str(analyst2.id)},
            ).status_code
            == 403
        )
        assert (
            analyst2_client.post(
                f"/api/v1/cases/{case_id}/status",
                json={"status": "IN_PROGRESS"},
            ).status_code
            == 403
        )
        assert (
            analyst2_client.post(
                f"/api/v1/cases/{case_id}/resolve",
                json={
                    "resolution_outcome": "FALSE_POSITIVE",
                    "resolution_explanation": "Unauthorized resolution attempt.",
                },
            ).status_code
            == 403
        )
        assert (
            analyst2_client.post(
                f"/api/v1/cases/{case_id}/notes",
                json={"category": "INITIAL_REVIEW", "content": "Unauthorized note"},
            ).status_code
            == 403
        )
        assert analyst2_client.get(f"/api/v1/cases/{case_id}/notes").status_code == 403
        assert (
            analyst2_client.post(
                f"/api/v1/cases/{case_id}/evidence",
                json={
                    "evidence_type": "TRANSACTION",
                    "reference_id": str(txn.id),
                    "summary": "Unauthorized evidence",
                },
            ).status_code
            == 403
        )
        assert analyst2_client.get(f"/api/v1/cases/{case_id}/evidence").status_code == 403
        assert analyst2_client.get(f"/api/v1/cases/{case_id}/timeline").status_code == 403
        assert (
            analyst2_client.post(
                f"/api/v1/cases/{case_id}/verifications",
                json={"verification_method": "SIMULATED_PHONE_CALL"},
            ).status_code
            == 403
        )
        assert analyst2_client.get(f"/api/v1/cases/{case_id}/verifications").status_code == 403
        assert (
            analyst2_client.post(
                f"/api/v1/cases/{case_id}/verifications/{verification_id}/complete",
                json={"outcome": "CONFIRMED_LEGITIMATE"},
            ).status_code
            == 403
        )

    # ADMIN has full access
    with client_as(admin) as admin_client:
        admin_list = admin_client.get("/api/v1/cases")
        assert admin_list.status_code == 200
        assert admin_list.json()["total"] == 1
        assert admin_client.get(f"/api/v1/cases/{case_id}").status_code == 200
        assert admin_client.get(f"/api/v1/cases/{case_id}/timeline").status_code == 200


def test_error_status_codes_404_409_422(
    sqlite_session: Session,
    users: dict[str, User],
    client_as,
) -> None:
    _, alert, _ = _seed_alert_and_txn(sqlite_session, "err")
    analyst1 = users["analyst1"]
    missing_id = uuid.uuid4()

    with client_as(analyst1) as analyst1_client:
        # 404 on missing alert / case
        assert (
            analyst1_client.post("/api/v1/cases", json={"alert_id": str(missing_id)}).status_code
            == 404
        )
        assert analyst1_client.get(f"/api/v1/cases/{missing_id}").status_code == 404

        # Create case
        create_resp = analyst1_client.post(
            "/api/v1/cases",
            json={"alert_id": str(alert.id), "assigned_analyst_id": str(analyst1.id)},
        )
        assert create_resp.status_code == 201
        case_id = create_resp.json()["id"]

        # 409 on duplicate case for same alert
        dup_resp = analyst1_client.post("/api/v1/cases", json={"alert_id": str(alert.id)})
        assert dup_resp.status_code == 409

        # 409 on invalid status transition (OPEN -> RESOLVED)
        bad_trans = analyst1_client.post(
            f"/api/v1/cases/{case_id}/status",
            json={"status": "RESOLVED"},
        )
        assert bad_trans.status_code == 409

        # 404 on missing verification
        assert (
            analyst1_client.post(
                f"/api/v1/cases/{case_id}/verifications/{missing_id}/complete",
                json={"outcome": "CONFIRMED_LEGITIMATE"},
            ).status_code
            == 404
        )

        # 409 on double verification completion
        ver_init = analyst1_client.post(
            f"/api/v1/cases/{case_id}/verifications",
            json={"verification_method": "SIMULATED_IN_APP_CONFIRMATION"},
        )
        assert ver_init.status_code == 201
        ver_id = ver_init.json()["id"]

        assert (
            analyst1_client.post(
                f"/api/v1/cases/{case_id}/verifications/{ver_id}/complete",
                json={"outcome": "CONFIRMED_LEGITIMATE"},
            ).status_code
            == 200
        )
        assert (
            analyst1_client.post(
                f"/api/v1/cases/{case_id}/verifications/{ver_id}/complete",
                json={"outcome": "CONFIRMED_FRAUD"},
            ).status_code
            == 409
        )

        # 422 on invalid enums / payloads
        assert (
            analyst1_client.post(
                "/api/v1/cases",
                json={"alert_id": str(alert.id), "priority": "ULTRA"},
            ).status_code
            == 422
        )
        assert (
            analyst1_client.post(
                f"/api/v1/cases/{case_id}/status",
                json={"status": "NONEXISTENT"},
            ).status_code
            == 422
        )
        assert (
            analyst1_client.post(
                f"/api/v1/cases/{case_id}/notes",
                json={"category": "BAD_CAT", "content": "x"},
            ).status_code
            == 422
        )
        assert (
            analyst1_client.post(
                f"/api/v1/cases/{case_id}/evidence",
                json={"evidence_type": "UNKNOWN", "reference_id": "123", "summary": "x"},
            ).status_code
            == 422
        )
        assert (
            analyst1_client.post(
                f"/api/v1/cases/{case_id}/verifications",
                json={"verification_method": "REAL_SMS"},
            ).status_code
            == 422
        )
        assert (
            analyst1_client.post(
                f"/api/v1/cases/{case_id}/verifications/{ver_id}/complete",
                json={"outcome": "PENDING"},
            ).status_code
            == 422
        )
        assert (
            analyst1_client.post(
                f"/api/v1/cases/{case_id}/resolve",
                json={"resolution_outcome": "FRAUD_CONFIRMED", "resolution_explanation": "abc"},
            ).status_code
            == 422
        )
