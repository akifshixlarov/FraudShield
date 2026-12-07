"""Pydantic v2 schemas for Phase 6 Shift Handovers."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class HandoverCreateRequest(BaseModel):
    """Request payload for creating an immutable analyst shift handover record."""

    incoming_analyst_id: uuid.UUID | None = None
    shift_start: datetime
    shift_end: datetime
    summary: str = Field(min_length=5, max_length=4000)
    critical_incidents_summary: str | None = Field(default=None, max_length=2000)
    outstanding_actions: str | None = Field(default=None, max_length=2000)
    alert_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    case_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    important_note_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)


class HandoverOut(BaseModel):
    """Serialized shift handover record with linked alert, case, and note IDs."""

    id: uuid.UUID
    handover_reference: str
    outgoing_analyst_id: uuid.UUID
    incoming_analyst_id: uuid.UUID | None
    shift_start: datetime
    shift_end: datetime
    summary: str
    critical_incidents_summary: str | None
    outstanding_actions: str | None
    important_note_ids: list[uuid.UUID]
    alert_ids: list[uuid.UUID]
    case_ids: list[uuid.UUID]
    created_at: datetime
