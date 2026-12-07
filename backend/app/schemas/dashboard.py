"""Pydantic v2 schemas for Phase 5 read-only dashboard summary endpoint."""

from __future__ import annotations

from pydantic import BaseModel

from app.schemas.alert import AlertOut
from app.schemas.case import CaseOut


class CountBucket(BaseModel):
    """Generic label/count aggregation bucket for dashboard charts."""

    label: str
    count: int


class TimeSeriesBucket(BaseModel):
    """UTC date-bucketed count for dashboard time-series charts."""

    date: str
    count: int


class DashboardSummaryOut(BaseModel):
    """Aggregated operational overview returned by GET /api/v1/dashboard/summary."""

    total_alerts: int
    new_alerts: int
    critical_alerts: int
    high_risk_customers: int
    open_cases: int
    in_progress_cases: int
    resolved_cases: int
    total_transactions: int
    total_login_events: int
    alerts_by_risk_level: list[CountBucket]
    alerts_over_time: list[TimeSeriesBucket]
    cases_by_status: list[CountBucket]
    recent_alerts: list[AlertOut]
    recent_cases: list[CaseOut]
