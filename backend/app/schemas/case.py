"""Pydantic v2 schemas for Phase 4 fraud case management, investigation, and verification."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

CasePriority = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
CaseStatus = Literal["OPEN", "IN_PROGRESS", "PENDING_CUSTOMER", "ESCALATED", "RESOLVED", "CLOSED"]
ResolutionOutcome = Literal[
    "FRAUD_CONFIRMED",
    "FALSE_POSITIVE",
    "LEGITIMATE_ACTIVITY",
    "INSUFFICIENT_EVIDENCE",
    "ESCALATED",
    "CUSTOMER_UNREACHABLE",
]
NoteCategory = Literal[
    "INITIAL_REVIEW",
    "TRANSACTION_REVIEW",
    "ACCOUNT_SECURITY_REVIEW",
    "CUSTOMER_CONTACT",
    "EVIDENCE_REVIEW",
    "ESCALATION",
    "FINAL_DECISION",
]
EvidenceType = Literal[
    "TRANSACTION",
    "LOGIN_EVENT",
    "DETECTION_RESULT",
    "CORRELATION_RESULT",
    "ALERT",
    "SECURITY_EVENT",
]
VerificationMethod = Literal[
    "SIMULATED_PHONE_CALL",
    "SIMULATED_EMAIL",
    "SIMULATED_IN_APP_CONFIRMATION",
]
VerificationOutcome = Literal[
    "CONFIRMED_LEGITIMATE",
    "CONFIRMED_FRAUD",
    "CUSTOMER_UNREACHABLE",
    "INCONCLUSIVE",
]


class CaseCreateRequest(BaseModel):
    """Request payload for creating a fraud case from an existing alert."""

    alert_id: uuid.UUID
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, min_length=1, max_length=2000)
    priority: CasePriority | None = None
    assigned_analyst_id: uuid.UUID | None = None


class CaseUpdateRequest(BaseModel):
    """Request payload for updating editable fields of an active fraud case."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, min_length=1, max_length=2000)
    priority: CasePriority | None = None


class CaseAssignRequest(BaseModel):
    """Request payload for assigning or reassigning a fraud case to an analyst."""

    assigned_analyst_id: uuid.UUID
    reason: str | None = Field(default=None, max_length=500)


class CaseStatusRequest(BaseModel):
    """Request payload for transitioning a fraud case status."""

    status: CaseStatus
    reason: str | None = Field(default=None, max_length=500)


class CaseResolveRequest(BaseModel):
    """Request payload for resolving (and optionally closing) a fraud case."""

    resolution_outcome: ResolutionOutcome
    resolution_explanation: str = Field(min_length=5, max_length=2000)
    close_immediately: bool = False


class CaseOut(BaseModel):
    """Fraud case output schema."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_reference: str
    customer_id: uuid.UUID
    primary_alert_id: uuid.UUID | None = None
    assigned_analyst_id: uuid.UUID | None = None
    created_by: uuid.UUID | None = None
    title: str
    description: str
    priority: str
    status: str
    resolution_outcome: str | None = None
    resolution_explanation: str | None = None
    resolved_by: uuid.UUID | None = None
    resolved_at: datetime | None = None
    closed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class NoteCreateRequest(BaseModel):
    """Request payload for appending a categorized investigation note to a case."""

    category: NoteCategory
    content: str = Field(min_length=1, max_length=4000)


class NoteOut(BaseModel):
    """Investigation note output schema."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    author_id: uuid.UUID | None = None
    category: str
    content: str
    created_at: datetime


class EvidenceCreateRequest(BaseModel):
    """Request payload for linking a forensic evidence reference to a case."""

    evidence_type: EvidenceType
    reference_id: str = Field(min_length=1, max_length=64)
    summary: str = Field(min_length=1, max_length=300)


class EvidenceOut(BaseModel):
    """Case evidence output schema."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    added_by: uuid.UUID | None = None
    evidence_type: str
    reference_id: str
    summary: str
    created_at: datetime


class CaseActivityOut(BaseModel):
    """Immutable case timeline activity output schema."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    actor_id: uuid.UUID | None = None
    activity_type: str
    description: str
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class VerificationInitiateRequest(BaseModel):
    """Request payload for initiating a simulated customer verification."""

    verification_method: VerificationMethod
    analyst_notes: str | None = Field(default=None, max_length=1000)


class VerificationCompleteRequest(BaseModel):
    """Request payload for completing a pending simulated customer verification."""

    outcome: VerificationOutcome
    analyst_notes: str | None = Field(default=None, max_length=1000)
    update_case_status: bool = False


class VerificationOut(BaseModel):
    """Simulated customer verification output schema."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    customer_id: uuid.UUID
    initiated_by: uuid.UUID | None = None
    verification_method: str
    verification_status: str
    outcome: str
    analyst_notes: str | None = None
    initiated_at: datetime
    completed_at: datetime | None = None
