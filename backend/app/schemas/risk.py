"""Pydantic v2 schemas for customer risk scoring evaluation and assessments."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.correlation.base import CorrelationPatternResult
from app.risk_scoring.schemas import RiskScoringResult
from app.schemas.alert import AlertOut


class RiskAssessmentOut(BaseModel):
    """Persisted customer risk assessment output schema."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    overall_score: int
    risk_level: str
    contributing_rule_codes: list[str]
    rule_contributions: list[dict[str, Any]]
    correlation_contribution: int
    correlation_ids: list[str] = Field(default_factory=list)
    explanation: str
    evaluated_at: datetime
    created_at: datetime


class RiskEvaluateRequest(BaseModel):
    """Request payload for full customer risk evaluation and alert generation."""

    transaction_limit: int = Field(default=20, ge=1, le=100)
    correlation_window_minutes: int | None = Field(default=None, ge=1, le=10080)
    dedup_window_minutes: int = Field(default=60, ge=1, le=10080)


class RiskEvaluateResponse(BaseModel):
    """Response payload containing persisted assessment, scoring breakdown, correlations, and alert."""

    assessment: RiskAssessmentOut
    scoring: RiskScoringResult
    correlations: list[CorrelationPatternResult]
    alert: AlertOut | None = None
    alert_created: bool
    alert_deduplicated: bool
