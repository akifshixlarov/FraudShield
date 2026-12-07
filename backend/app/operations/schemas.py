"""Pydantic v2 schemas for Phase 6 Operational Performance Metrics."""

from __future__ import annotations

import uuid

from pydantic import BaseModel

from app.schemas.dashboard import CountBucket


class AnalystWorkloadItem(BaseModel):
    """Case workload summary for an individual analyst."""

    analyst_id: uuid.UUID
    username: str
    active_cases: int
    resolved_cases: int


class OperationalMetricsOut(BaseModel):
    """Alert triage, case resolution SLAs, backlogs, and analyst workload."""

    average_alert_ack_minutes: float | None
    average_alert_resolve_minutes: float | None
    average_case_resolve_minutes: float | None
    open_and_unresolved_cases: int
    alert_backlog: int
    alerts_by_status: list[CountBucket]
    cases_by_status: list[CountBucket]
    analyst_workload: list[AnalystWorkloadItem]
