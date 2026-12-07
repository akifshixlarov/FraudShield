"""Phase 6 Automated Reporting (JSON/CSV/PDF) and Shift Handover API tests (SQLite-isolated)."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import datetime, timedelta, timezone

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
from app.models.customer import Customer
from app.models.fraud_alert import FraudAlert
from app.models.fraud_case import FraudCase, InvestigationNote
from app.models.fraud_rule import FraudRule
from app.models.user import User, UserRole
from app.reporting.service import ReportingService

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
        username="admin_r6",
        email="admin_r6@example.test",
        password_hash="hashed",
        role=UserRole.ADMIN,
        is_active=True,
    )
    analyst1 = User(
        username="analyst1_r6",
        email="analyst1_r6@example.test",
        password_hash="hashed",
        role=UserRole.ANALYST,
        is_active=True,
    )
    analyst2 = User(
        username="analyst2_r6",
        email="analyst2_r6@example.test",
        password_hash="hashed",
        role=UserRole.ANALYST,
        is_active=True,
    )
    sqlite_session.add_all([admin, analyst1, analyst2])
    sqlite_session.flush()

    customer = Customer(
        customer_reference="CUST-R6-001",
        first_name="Synthetic",
        last_name="User",
        email="cust_r6@example.test",
        phone_number="+994500000007",
        customer_status="ACTIVE",
    )
    sqlite_session.add(customer)
    sqlite_session.flush()

    # Include a formula-like rule_name to verify CSV formula injection protection end-to-end
    rule = FraudRule(
        rule_code="TXN_VELOCITY",
        rule_name="=CMD|'/C calc'!A0",
        description="Velocity rule",
        rule_category="TRANSACTION",
        default_risk_score=35,
        is_enabled=True,
        parameters={"window_minutes": 5, "max_transactions": 3},
    )
    alert = FraudAlert(
        customer_id=customer.id,
        dedup_key="dedup-r6-1",
        related_transaction_ids=[],
        related_rule_codes=["TXN_VELOCITY"],
        risk_score=70,
        risk_level="HIGH",
        priority="HIGH",
        status="NEW",
        title="Velocity Alert",
        description="Rapid transactions",
        evidence={},
        created_at=NOW - timedelta(hours=1),
    )
    sqlite_session.add_all([rule, alert])
    sqlite_session.flush()

    case_a1 = FraudCase(
        case_reference="CASE-R6-001",
        customer_id=customer.id,
        primary_alert_id=alert.id,
        assigned_analyst_id=analyst1.id,
        created_by=analyst1.id,
        title="Analyst 1 Case",
        description="Open case",
        priority="HIGH",
        status="OPEN",
    )
    case_a2 = FraudCase(
        case_reference="CASE-R6-002",
        customer_id=customer.id,
        assigned_analyst_id=analyst2.id,
        created_by=analyst2.id,
        title="Analyst 2 Case",
        description="Restricted case",
        priority="MEDIUM",
        status="IN_PROGRESS",
    )
    sqlite_session.add_all([case_a1, case_a2])
    sqlite_session.commit()

    return {
        "admin": admin,
        "analyst1": analyst1,
        "analyst2": analyst2,
        "alert": alert,
        "case_a1": case_a1,
        "case_a2": case_a2,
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


def test_csv_formula_injection_sanitization() -> None:
    assert ReportingService.sanitize_csv_cell("=SUM(A1:A2)") == "'=SUM(A1:A2)"
    assert ReportingService.sanitize_csv_cell("+1+1") == "'+1+1"
    assert ReportingService.sanitize_csv_cell("-2+3") == "'-2+3"
    assert ReportingService.sanitize_csv_cell("@cmd") == "'@cmd"
    assert ReportingService.sanitize_csv_cell("\t=1") == "'\t=1"
    assert ReportingService.sanitize_csv_cell("  =HYPERLINK()") == "'  =HYPERLINK()"
    assert ReportingService.sanitize_csv_cell("SAFE_VALUE") == "SAFE_VALUE"


def test_reports_summary_and_csv_pdf_exports(
    sqlite_session: Session, seeded_data: dict[str, object]
) -> None:
    analyst1 = seeded_data["analyst1"]
    assert isinstance(analyst1, User)

    # Unauthenticated rejected
    unauth = _make_client(sqlite_session, None)
    try:
        assert unauth.get("/api/v1/reports").status_code == 401
        assert unauth.get("/api/v1/reports/export").status_code == 401
    finally:
        app.dependency_overrides.clear()

    client = _make_client(sqlite_session, analyst1)
    try:
        for period in ["DAILY", "WEEKLY", "MONTHLY"]:
            resp = client.get("/api/v1/reports", params={"period": period})
            assert resp.status_code == 200
            body = resp.json()
            assert body["reporting_period"] == period
            assert body["false_positive_analytics"]["total_alerts"] == 1

        csv_resp = client.get("/api/v1/reports/export", params={"period": "DAILY", "format": "csv"})
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.headers["content-type"]
        assert "attachment; filename=\"fraudshield_report_daily_" in csv_resp.headers["content-disposition"]
        csv_text = csv_resp.text
        assert "'=CMD|'/C calc'!A0" in csv_text

        pdf_resp = client.get("/api/v1/reports/export", params={"period": "WEEKLY", "format": "pdf"})
        assert pdf_resp.status_code == 200
        assert pdf_resp.headers["content-type"] == "application/pdf"
        assert pdf_resp.content.startswith(b"%PDF-1.4")
        assert b"%%EOF" in pdf_resp.content
    finally:
        app.dependency_overrides.clear()


def test_shift_handovers_workflow_idor_and_no_status_mutation(
    sqlite_session: Session, seeded_data: dict[str, object]
) -> None:
    analyst1 = seeded_data["analyst1"]
    analyst2 = seeded_data["analyst2"]
    alert = seeded_data["alert"]
    case_a1 = seeded_data["case_a1"]
    case_a2 = seeded_data["case_a2"]
    assert isinstance(analyst1, User)
    assert isinstance(analyst2, User)
    assert isinstance(alert, FraudAlert)
    assert isinstance(case_a1, FraudCase)
    assert isinstance(case_a2, FraudCase)

    unauth = _make_client(sqlite_session, None)
    try:
        assert unauth.get("/api/v1/handovers").status_code == 401
    finally:
        app.dependency_overrides.clear()

    client = _make_client(sqlite_session, analyst1)
    try:
        # Invalid window -> 422
        bad_win = client.post(
            "/api/v1/handovers",
            json={
                "shift_start": NOW.isoformat(),
                "shift_end": (NOW - timedelta(hours=1)).isoformat(),
                "summary": "Invalid shift window",
            },
        )
        assert bad_win.status_code == 422

        # IDOR: analyst1 cannot link analyst2's restricted case -> 403
        idor = client.post(
            "/api/v1/handovers",
            json={
                "shift_start": (NOW - timedelta(hours=8)).isoformat(),
                "shift_end": NOW.isoformat(),
                "summary": "Attempting to link another analyst case",
                "case_ids": [str(case_a2.id)],
            },
        )
        assert idor.status_code == 403

        # Valid handover creation
        create_resp = client.post(
            "/api/v1/handovers",
            json={
                "incoming_analyst_id": str(analyst2.id),
                "shift_start": (NOW - timedelta(hours=8)).isoformat(),
                "shift_end": NOW.isoformat(),
                "summary": "Night shift handover: 1 high alert and 1 open case pending review.",
                "critical_incidents_summary": "Velocity alert pending customer outreach.",
                "outstanding_actions": "Follow up on CASE-R6-001.",
                "alert_ids": [str(alert.id)],
                "case_ids": [str(case_a1.id)],
            },
        )
        assert create_resp.status_code == 201
        ho = create_resp.json()
        assert ho["handover_reference"].startswith("HO-")
        assert ho["outgoing_analyst_id"] == str(analyst1.id)
        assert ho["incoming_analyst_id"] == str(analyst2.id)
        assert ho["alert_ids"] == [str(alert.id)]
        assert ho["case_ids"] == [str(case_a1.id)]

        # Verify alert & case statuses were NOT modified by handover
        sqlite_session.refresh(alert)
        sqlite_session.refresh(case_a1)
        assert alert.status == "NEW"
        assert case_a1.status == "OPEN"

        # List & get handover
        list_resp = client.get("/api/v1/handovers")
        assert list_resp.status_code == 200
        assert list_resp.json()["total"] == 1

        get_resp = client.get(f"/api/v1/handovers/{ho['id']}")
        assert get_resp.status_code == 200
        assert get_resp.json()["id"] == ho["id"]

        missing_resp = client.get(f"/api/v1/handovers/{uuid.uuid4()}")
        assert missing_resp.status_code == 404

        # Security regression: analyst1 cannot link an InvestigationNote from analyst2's restricted case
        note_a2 = InvestigationNote(
            case_id=case_a2.id,
            author_id=analyst2.id,
            category="INITIAL_REVIEW",
            content="Restricted note",
        )
        sqlite_session.add(note_a2)
        sqlite_session.commit()
        note_idor = client.post(
            "/api/v1/handovers",
            json={
                "shift_start": (NOW - timedelta(hours=8)).isoformat(),
                "shift_end": NOW.isoformat(),
                "summary": "Probing restricted note ID",
                "important_note_ids": [str(note_a2.id)],
            },
        )
        assert note_idor.status_code == 403
    finally:
        app.dependency_overrides.clear()

    # Security regression: unrelated analyst3 cannot view analyst1->analyst2 handover
    analyst3 = User(
        username="analyst3_r6",
        email="analyst3_r6@example.test",
        password_hash="hashed",
        role=UserRole.ANALYST,
        is_active=True,
    )
    sqlite_session.add(analyst3)
    sqlite_session.commit()
    client3 = _make_client(sqlite_session, analyst3)
    try:
        assert client3.get("/api/v1/handovers").json()["total"] == 0
        assert client3.get(f"/api/v1/handovers/{ho['id']}").status_code == 403
    finally:
        app.dependency_overrides.clear()
