"""Pydantic v2 request and response schemas for Phase 2 detection endpoints."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field

from app.detection.base import RuleEvaluationResult


class DetectionEvaluationResponse(BaseModel):
    """Structured explainable response for detection rule evaluations."""

    evaluated_count: int = Field(ge=0)
    matched_count: int = Field(ge=0)
    results: list[RuleEvaluationResult] = Field(default_factory=list)


class TransactionEvaluateRequest(BaseModel):
    """Optional request body for evaluating rules against a single transaction."""

    rule_codes: list[str] | None = None


class CustomerTransactionsEvaluateRequest(BaseModel):
    """Request body for evaluating transaction rules across a customer's recent transactions."""

    limit: int = Field(default=20, ge=1, le=100)
    rule_codes: list[str] | None = None


class CustomerSecurityEvaluateRequest(BaseModel):
    """Request body for evaluating Account Takeover rules for a customer."""

    login_event_id: uuid.UUID | None = None
    rule_codes: list[str] | None = None


class SingleRuleEvaluateRequest(BaseModel):
    """Request body for evaluating a single registered detection rule."""

    customer_id: uuid.UUID
    transaction_id: uuid.UUID | None = None
    login_event_id: uuid.UUID | None = None
