"""Pydantic v2 schemas for multi-event correlation evaluation and results."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.correlation.base import CorrelationPatternResult


class CorrelationResultOut(BaseModel):
    """Persisted correlation result output schema."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    pattern_code: str
    pattern_name: str
    correlation_fingerprint: str
    window_minutes: int
    matched_rule_codes: list[str]
    source_transaction_ids: list[str] = Field(default_factory=list)
    source_login_event_ids: list[str] = Field(default_factory=list)
    source_security_event_ids: list[str] = Field(default_factory=list)
    source_beneficiary_ids: list[str] = Field(default_factory=list)
    evidence: dict[str, Any] = Field(default_factory=dict)
    explanation: str
    correlation_timestamp: datetime
    created_at: datetime


class CorrelationEvaluateRequest(BaseModel):
    """Request payload for running multi-event correlation evaluation."""

    window_minutes: int | None = Field(default=None, ge=1, le=10080)


class CorrelationEvaluateResponse(BaseModel):
    """Response payload summarizing evaluated correlation patterns."""

    customer_id: uuid.UUID
    evaluated_patterns: int = Field(ge=0)
    matched_count: int = Field(ge=0)
    results: list[CorrelationPatternResult]
