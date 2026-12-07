"""Phase 5 read-only dashboard summary endpoint."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.permissions import require_analyst_or_admin
from app.db.session import get_db
from app.models.fraud_alert import FraudAlert
from app.models.fraud_case import FraudCase
from app.models.login_event import LoginEvent
from app.models.risk_assessment import RiskAssessment
from app.models.transaction import Transaction
from app.models.user import User, UserRole
from app.schemas.alert import AlertOut
from app.schemas.case import CaseOut
from app.schemas.dashboard import CountBucket, DashboardSummaryOut, TimeSeriesBucket

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

_RISK_LEVELS: tuple[str, ...] = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
_HIGH_RISK_LEVELS: tuple[str, ...] = ("HIGH", "CRITICAL")
_CASE_STATUSES: tuple[str, ...] = (
    "OPEN",
    "IN_PROGRESS",
    "PENDING_CUSTOMER",
    "ESCALATED",
    "RESOLVED",
    "CLOSED",
)


def _case_scope_filters(current_user: User) -> list[Any]:
    """Scope case visibility for non-admin analysts to unassigned or own cases."""
    if current_user.role == UserRole.ADMIN:
        return []
    return [
        or_(
            FraudCase.assigned_analyst_id.is_(None),
            FraudCase.assigned_analyst_id == current_user.id,
        )
    ]


@router.get("/summary", response_model=DashboardSummaryOut)
def get_dashboard_summary(
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> DashboardSummaryOut:
    """Return read-only operational aggregates and recent activity for the dashboard."""
    alert_risk_rows = db.execute(
        select(FraudAlert.risk_level, func.count(FraudAlert.id)).group_by(FraudAlert.risk_level)
    ).all()
    alert_risk_counts = {str(level): int(count) for level, count in alert_risk_rows}
    total_alerts = sum(alert_risk_counts.values())
    critical_alerts = alert_risk_counts.get("CRITICAL", 0)

    new_alerts = (
        db.scalar(select(func.count(FraudAlert.id)).where(FraudAlert.status == "NEW")) or 0
    )

    latest_eval_subq = (
        select(
            RiskAssessment.customer_id,
            func.max(RiskAssessment.evaluated_at).label("max_evaluated_at"),
        )
        .group_by(RiskAssessment.customer_id)
        .subquery()
    )
    high_risk_assessment_customers = set(
        db.scalars(
            select(RiskAssessment.customer_id)
            .join(
                latest_eval_subq,
                (RiskAssessment.customer_id == latest_eval_subq.c.customer_id)
                & (RiskAssessment.evaluated_at == latest_eval_subq.c.max_evaluated_at),
            )
            .where(RiskAssessment.risk_level.in_(_HIGH_RISK_LEVELS))
            .distinct()
        ).all()
    )
    high_risk_alert_customers = set(
        db.scalars(
            select(FraudAlert.customer_id)
            .where(FraudAlert.risk_level.in_(_HIGH_RISK_LEVELS))
            .distinct()
        ).all()
    )
    high_risk_customers = len(high_risk_assessment_customers | high_risk_alert_customers)

    case_filters = _case_scope_filters(current_user)
    case_status_rows = db.execute(
        select(FraudCase.status, func.count(FraudCase.id))
        .where(*case_filters)
        .group_by(FraudCase.status)
    ).all()
    case_status_counts = {str(case_status): int(count) for case_status, count in case_status_rows}

    total_transactions = db.scalar(select(func.count(Transaction.id))) or 0
    total_login_events = db.scalar(select(func.count(LoginEvent.id))) or 0

    alert_time_rows = db.execute(
        select(func.date(FraudAlert.created_at), func.count(FraudAlert.id))
        .group_by(func.date(FraudAlert.created_at))
        .order_by(func.date(FraudAlert.created_at).asc())
    ).all()

    recent_alert_rows = db.scalars(
        select(FraudAlert).order_by(FraudAlert.created_at.desc()).limit(5)
    ).all()
    recent_case_rows = db.scalars(
        select(FraudCase)
        .where(*case_filters)
        .order_by(FraudCase.created_at.desc())
        .limit(5)
    ).all()

    return DashboardSummaryOut(
        total_alerts=int(total_alerts),
        new_alerts=int(new_alerts),
        critical_alerts=int(critical_alerts),
        high_risk_customers=high_risk_customers,
        open_cases=case_status_counts.get("OPEN", 0),
        in_progress_cases=case_status_counts.get("IN_PROGRESS", 0),
        resolved_cases=case_status_counts.get("RESOLVED", 0),
        total_transactions=int(total_transactions),
        total_login_events=int(total_login_events),
        alerts_by_risk_level=[
            CountBucket(label=level, count=alert_risk_counts.get(level, 0))
            for level in _RISK_LEVELS
        ],
        alerts_over_time=[
            TimeSeriesBucket(date=str(bucket_date), count=int(count))
            for bucket_date, count in alert_time_rows
            if bucket_date is not None
        ],
        cases_by_status=[
            CountBucket(label=case_status, count=case_status_counts.get(case_status, 0))
            for case_status in _CASE_STATUSES
        ],
        recent_alerts=[AlertOut.model_validate(alert) for alert in recent_alert_rows],
        recent_cases=[CaseOut.model_validate(case) for case in recent_case_rows],
    )
