"""Pydantic v2 schemas for fraud alert triage and lifecycle endpoints."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AlertOut(BaseModel):
    """Fraud alert output schema."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    risk_assessment_id: uuid.UUID | None = None
    correlation_result_id: uuid.UUID | None = None
    dedup_key: str
    related_transaction_ids: list[str] = Field(default_factory=list)
    related_rule_codes: list[str] = Field(default_factory=list)
    risk_score: int
    risk_level: str
    priority: str
    status: str
    title: str
    description: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    acknowledged_by: uuid.UUID | None = None
    acknowledged_at: datetime | None = None
    resolved_by: uuid.UUID | None = None
    resolved_at: datetime | None = None
    resolution_note: str | None = None
    created_at: datetime
    updated_at: datetime


class AlertResolveRequest(BaseModel):
    """Optional resolution note when resolving an acknowledged alert."""

    resolution_note: str | None = Field(default=None, max_length=1000)
