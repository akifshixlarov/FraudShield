"""Pydantic v2 schemas for Phase 6 Automated Reporting."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.analytics.schemas import (
    AtoAnalyticsOut,
    FalsePositiveAnalyticsOut,
    FraudAnalyticsOut,
    RiskAnalyticsOut,
    RuleEffectivenessOut,
)
from app.operations.schemas import OperationalMetricsOut

ReportPeriod = Literal["DAILY", "WEEKLY", "MONTHLY"]


class ReportSummaryOut(BaseModel):
    """Structured fraud, ATO, risk, rule, and operational summary report."""

    reporting_period: ReportPeriod
    start_date: datetime
    end_date: datetime
    generated_at: datetime
    fraud_analytics: FraudAnalyticsOut
    ato_analytics: AtoAnalyticsOut
    risk_analytics: RiskAnalyticsOut
    false_positive_analytics: FalsePositiveAnalyticsOut
    rule_effectiveness: RuleEffectivenessOut
    operational_metrics: OperationalMetricsOut
    explanations: list[str]
