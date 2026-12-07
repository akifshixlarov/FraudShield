"""Shared contracts and base classes for deterministic, explainable detection rules."""

import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session


def utc_now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(timezone.utc)


class RuleEvaluationResult(BaseModel):
    """Explainable output produced by evaluating a single detection rule."""

    rule_code: str
    rule_name: str
    rule_category: Literal["TRANSACTION", "ACCOUNT_TAKEOVER"]
    matched: bool
    customer_id: uuid.UUID
    related_transaction_id: uuid.UUID | None = None
    related_login_event_id: uuid.UUID | None = None
    detection_timestamp: datetime
    evidence: dict[str, Any] = Field(default_factory=dict)
    explanation: str
    evaluated_parameters: dict[str, Any] = Field(default_factory=dict)


class InvalidRuleConfigError(ValueError):
    """Raised when a rule's configured parameters fail validation."""


class BaseDetectionRule(ABC):
    """Abstract base class for all Transaction and Account Takeover detection rules."""

    rule_code: ClassVar[str]
    default_rule_name: ClassVar[str]
    rule_category: ClassVar[Literal["TRANSACTION", "ACCOUNT_TAKEOVER"]]
    default_parameters: ClassVar[dict[str, Any]]

    def resolve_parameters(self, raw_params: dict[str, Any] | None) -> dict[str, Any]:
        """Merge default parameters with stored overrides and validate bounds."""
        merged = dict(self.default_parameters)
        if raw_params:
            unknown_keys = set(raw_params.keys()) - set(self.default_parameters.keys())
            if unknown_keys:
                raise InvalidRuleConfigError(
                    f"Unknown parameter(s) for {self.rule_code}: {sorted(unknown_keys)}"
                )
            merged.update(raw_params)
        self._validate_parameters(merged)
        return merged

    def _validate_parameters(self, params: dict[str, Any]) -> None:
        """Validate parameter types against default_parameters and positive numeric bounds."""
        for key, value in params.items():
            default_val = self.default_parameters.get(key)
            if isinstance(default_val, bool):
                if not isinstance(value, bool):
                    raise InvalidRuleConfigError(
                        f"Parameter '{key}' for {self.rule_code} must be a boolean"
                    )
            elif isinstance(default_val, int):
                if isinstance(value, bool) or not isinstance(value, int):
                    raise InvalidRuleConfigError(
                        f"Parameter '{key}' for {self.rule_code} must be an integer"
                    )
                if value <= 0:
                    raise InvalidRuleConfigError(
                        f"Parameter '{key}' for {self.rule_code} must be > 0, got {value}"
                    )
            elif isinstance(default_val, float):
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise InvalidRuleConfigError(
                        f"Parameter '{key}' for {self.rule_code} must be a number"
                    )
                if value <= 0:
                    raise InvalidRuleConfigError(
                        f"Parameter '{key}' for {self.rule_code} must be > 0, got {value}"
                    )
            elif isinstance(default_val, list):
                if not isinstance(value, list):
                    raise InvalidRuleConfigError(
                        f"Parameter '{key}' for {self.rule_code} must be a list"
                    )

    def disabled_result(
        self,
        *,
        customer_id: uuid.UUID,
        parameters: dict[str, Any],
        rule_name: str | None = None,
        related_transaction_id: uuid.UUID | None = None,
        related_login_event_id: uuid.UUID | None = None,
        detection_timestamp: datetime | None = None,
    ) -> RuleEvaluationResult:
        """Return a standardized non-matching result when a rule is disabled."""
        return RuleEvaluationResult(
            rule_code=self.rule_code,
            rule_name=rule_name or self.default_rule_name,
            rule_category=self.rule_category,
            matched=False,
            customer_id=customer_id,
            related_transaction_id=related_transaction_id,
            related_login_event_id=related_login_event_id,
            detection_timestamp=detection_timestamp or utc_now(),
            evidence={"rule_enabled": False},
            explanation=f"Rule {self.rule_code} is disabled and was skipped.",
            evaluated_parameters=parameters,
        )

    @abstractmethod
    def evaluate(
        self,
        db: Session,
        *,
        customer_id: uuid.UUID,
        parameters: dict[str, Any],
        rule_name: str | None = None,
        transaction_id: uuid.UUID | None = None,
        login_event_id: uuid.UUID | None = None,
    ) -> RuleEvaluationResult:
        """Evaluate the rule deterministically and return an explainable result."""
