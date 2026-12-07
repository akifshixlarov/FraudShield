"""Pydantic schemas for deterministic risk scoring configuration and results."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class RuleContribution(BaseModel):
    """Explainable contribution of a single matched detection rule."""

    rule_code: str
    rule_category: Literal["TRANSACTION", "ACCOUNT_TAKEOVER"]
    base_weight: int = Field(ge=0, le=100)
    multiplier: float = Field(gt=0.0, le=1.0)
    contribution: int = Field(ge=0)
    reason: str


class RiskScoringConfigData(BaseModel):
    """Validated configuration parameters for deterministic customer risk scoring."""

    low_max: int = 29
    medium_max: int = 59
    high_max: int = 79
    category_cap: int = 65
    diminishing_factor: float = 0.70
    cross_category_bonus: int = 15
    correlation_bonus_per_pattern: int = 10
    correlation_bonus_cap: int = 25
    rule_weight_overrides: dict[str, int] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_scoring_bounds(self) -> "RiskScoringConfigData":
        """Ensure thresholds, diminishing factor, category cap, and weight overrides are valid."""
        if not (0 <= self.low_max < self.medium_max < self.high_max < 100):
            raise ValueError(
                "Thresholds must satisfy 0 <= low_max < medium_max < high_max < 100"
            )
        if not (0 < self.diminishing_factor <= 1.0):
            raise ValueError("diminishing_factor must be in (0, 1.0]")
        if not (1 <= self.category_cap <= 100):
            raise ValueError("category_cap must be between 1 and 100")
        if self.cross_category_bonus < 0:
            raise ValueError("cross_category_bonus must be >= 0")
        if self.correlation_bonus_per_pattern < 0:
            raise ValueError("correlation_bonus_per_pattern must be >= 0")
        if self.correlation_bonus_cap < 0:
            raise ValueError("correlation_bonus_cap must be >= 0")

        for rule_code, weight in self.rule_weight_overrides.items():
            if not (0 <= weight <= 100):
                raise ValueError(
                    f"Rule weight override for '{rule_code}' must be between 0 and 100, got {weight}"
                )

        return self


class RiskScoringResult(BaseModel):
    """Complete, explainable risk scoring assessment for a customer."""

    customer_id: uuid.UUID
    overall_score: int = Field(ge=0, le=100)
    risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    contributing_rule_codes: list[str]
    rule_contributions: list[RuleContribution]
    correlation_contribution: int = Field(ge=0)
    matched_correlation_patterns: list[str]
    explanation: str
    evaluated_at: datetime
