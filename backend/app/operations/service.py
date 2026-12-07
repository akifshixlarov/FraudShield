"""Phase 6 Operational Performance Metrics service."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.fraud_alert import FraudAlert
from app.models.fraud_case import FraudCase
from app.models.user import User, UserRole
from app.operations.schemas import AnalystWorkloadItem, OperationalMetricsOut
from app.schemas.dashboard import CountBucket

_ALERT_STATUSES: tuple[str, ...] = ("NEW", "ACKNOWLEDGED", "RESOLVED")
_CASE_STATUSES: tuple[str, ...] = (
    "OPEN",
    "IN_PROGRESS",
    "PENDING_CUSTOMER",
    "ESCALATED",
    "RESOLVED",
    "CLOSED",
)
_COMPLETED_CASE_STATUSES: frozenset[str] = frozenset({"RESOLVED", "CLOSED"})
_BACKLOG_ALERT_STATUSES: frozenset[str] = frozenset({"NEW", "ACKNOWLEDGED"})


def _normalize_utc(dt: datetime | None) -> datetime | None:
    """Normalize a datetime to UTC, treating naive datetimes as UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _date_filters(
    column: Any,
    start_date: datetime | None,
    end_date: datetime | None,
) -> list[Any]:
    """Build SQLAlchemy >= / <= filters for a timestamp column."""
    filters: list[Any] = []
    start_utc = _normalize_utc(start_date)
    end_utc = _normalize_utc(end_date)
    if start_utc is not None:
        filters.append(column >= start_utc)
    if end_utc is not None:
        filters.append(column <= end_utc)
    return filters


def _case_scope_filters(actor: User | None) -> list[Any]:
    """Scope case visibility for non-admin analysts to unassigned or own cases."""
    if actor is None or actor.role == UserRole.ADMIN:
        return []
    return [
        or_(
            FraudCase.assigned_analyst_id.is_(None),
            FraudCase.assigned_analyst_id == actor.id,
        )
    ]


def _average_duration_minutes(pairs: list[tuple[datetime | None, datetime | None]]) -> float | None:
    """Compute average duration in minutes over valid (start, end) pairs where end >= start."""
    durations: list[float] = []
    for start_dt, end_dt in pairs:
        start_utc = _normalize_utc(start_dt)
        end_utc = _normalize_utc(end_dt)
        if start_utc is None or end_utc is None or end_utc < start_utc:
            continue
        durations.append((end_utc - start_utc).total_seconds() / 60.0)
    if not durations:
        return None
    return round(sum(durations) / len(durations), 2)


class OperationalMetricsService:
    """Read-only operational SLA, backlog, and analyst workload metrics."""

    @staticmethod
    def get_metrics(
        db: Session,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        actor: User | None = None,
    ) -> OperationalMetricsOut:
        """Compute operational performance metrics over stored alerts and cases."""
        alert_filters = _date_filters(FraudAlert.created_at, start_date, end_date)
        case_filters = [
            *_date_filters(FraudCase.created_at, start_date, end_date),
            *_case_scope_filters(actor),
        ]

        alert_rows = db.execute(
            select(
                FraudAlert.status,
                FraudAlert.created_at,
                FraudAlert.acknowledged_at,
                FraudAlert.resolved_at,
            ).where(*alert_filters)
        ).all()

        alert_status_counts: dict[str, int] = {status: 0 for status in _ALERT_STATUSES}
        ack_pairs: list[tuple[datetime | None, datetime | None]] = []
        alert_resolve_pairs: list[tuple[datetime | None, datetime | None]] = []
        alert_backlog = 0

        for status, created_at, acknowledged_at, resolved_at in alert_rows:
            status_str = str(status)
            alert_status_counts[status_str] = alert_status_counts.get(status_str, 0) + 1
            if status_str in _BACKLOG_ALERT_STATUSES:
                alert_backlog += 1
            if acknowledged_at is not None:
                ack_pairs.append((created_at, acknowledged_at))
            if resolved_at is not None:
                alert_resolve_pairs.append((created_at, resolved_at))

        alerts_by_status = [
            CountBucket(label=status, count=alert_status_counts.get(status, 0))
            for status in _ALERT_STATUSES
        ]

        case_rows = db.execute(
            select(
                FraudCase.status,
                FraudCase.assigned_analyst_id,
                FraudCase.created_at,
                FraudCase.resolved_at,
            ).where(*case_filters)
        ).all()

        case_status_counts: dict[str, int] = {status: 0 for status in _CASE_STATUSES}
        case_resolve_pairs: list[tuple[datetime | None, datetime | None]] = []
        open_and_unresolved_cases = 0
        analyst_active: dict[uuid.UUID, int] = defaultdict(int)
        analyst_resolved: dict[uuid.UUID, int] = defaultdict(int)

        for status, assigned_analyst_id, created_at, resolved_at in case_rows:
            status_str = str(status)
            case_status_counts[status_str] = case_status_counts.get(status_str, 0) + 1
            is_completed = status_str in _COMPLETED_CASE_STATUSES
            if not is_completed:
                open_and_unresolved_cases += 1
            if resolved_at is not None:
                case_resolve_pairs.append((created_at, resolved_at))
            if assigned_analyst_id is not None:
                if is_completed:
                    analyst_resolved[assigned_analyst_id] += 1
                else:
                    analyst_active[assigned_analyst_id] += 1

        cases_by_status = [
            CountBucket(label=status, count=case_status_counts.get(status, 0))
            for status in _CASE_STATUSES
        ]

        user_query = select(User.id, User.username).where(
            User.is_active.is_(True),
            User.role == UserRole.ANALYST,
        )
        if actor is not None and actor.role != UserRole.ADMIN:
            user_query = user_query.where(User.id == actor.id)

        analyst_users = db.execute(user_query).all()
        analyst_workload = sorted(
            [
                AnalystWorkloadItem(
                    analyst_id=user_id,
                    username=username,
                    active_cases=analyst_active.get(user_id, 0),
                    resolved_cases=analyst_resolved.get(user_id, 0),
                )
                for user_id, username in analyst_users
            ],
            key=lambda item: (-item.active_cases, item.username),
        )

        return OperationalMetricsOut(
            average_alert_ack_minutes=_average_duration_minutes(ack_pairs),
            average_alert_resolve_minutes=_average_duration_minutes(alert_resolve_pairs),
            average_case_resolve_minutes=_average_duration_minutes(case_resolve_pairs),
            open_and_unresolved_cases=open_and_unresolved_cases,
            alert_backlog=alert_backlog,
            alerts_by_status=alerts_by_status,
            cases_by_status=cases_by_status,
            analyst_workload=analyst_workload,
        )
