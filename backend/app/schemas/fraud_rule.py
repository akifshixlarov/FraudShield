"""Fraud Rule metadata Pydantic schemas."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class FraudRuleOut(BaseModel):
    """Fraud rule metadata output schema."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rule_code: str
    rule_name: str
    description: str
    rule_category: str
    default_risk_score: int
    is_enabled: bool
    parameters: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class FraudRuleCreate(BaseModel):
    """Admin-only schema to create a fraud rule configuration record."""

    rule_code: str = Field(min_length=3, max_length=48, pattern=r"^[A-Z0-9_]+$")
    rule_name: str = Field(min_length=3, max_length=120)
    description: str = Field(min_length=5, max_length=1000)
    rule_category: str = Field(min_length=2, max_length=64)
    default_risk_score: int = Field(ge=0, le=100)
    is_enabled: bool = True
    parameters: dict[str, Any] = Field(default_factory=dict)


class FraudRuleUpdate(BaseModel):
    """Admin-only schema to update a fraud rule configuration record."""

    rule_name: str | None = Field(default=None, min_length=3, max_length=120)
    description: str | None = Field(default=None, min_length=5, max_length=1000)
    rule_category: str | None = Field(default=None, min_length=2, max_length=64)
    default_risk_score: int | None = Field(default=None, ge=0, le=100)
    is_enabled: bool | None = None
    parameters: dict[str, Any] | None = None
