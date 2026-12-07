"""Account Takeover (ATO) Detection Engine."""

from __future__ import annotations

import uuid
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.detection.account_takeover.rules import ALL_ATO_RULES
from app.detection.base import BaseDetectionRule, RuleEvaluationResult
from app.models.fraud_rule import FraudRule
from app.models.login_event import LoginEvent


class AccountTakeoverDetectionEngine:
    """Deterministic rule engine evaluating Account Takeover signals for a customer."""

    def __init__(self, rules: Sequence[BaseDetectionRule] | None = None) -> None:
        instances = list(rules) if rules is not None else [rule_cls() for rule_cls in ALL_ATO_RULES]
        self._rules: dict[str, BaseDetectionRule] = {rule.rule_code: rule for rule in instances}

    @property
    def rule_codes(self) -> tuple[str, ...]:
        """Return registered ATO rule codes in deterministic evaluation order."""
        return tuple(self._rules.keys())

    def evaluate_customer_security(
        self,
        db: Session,
        customer_id: uuid.UUID,
        login_event_id: uuid.UUID | None = None,
        rule_codes: Sequence[str] | None = None,
    ) -> list[RuleEvaluationResult]:
        """Evaluate enabled ATO rules for a customer and return explainable results."""
        selected_codes = list(rule_codes) if rule_codes is not None else list(self._rules.keys())
        unknown_codes = [code for code in selected_codes if code not in self._rules]
        if unknown_codes:
            raise ValueError(f"Unknown ATO rule code(s): {unknown_codes}")

        if login_event_id is not None:
            target_login = db.scalar(
                select(LoginEvent).where(
                    LoginEvent.id == login_event_id,
                    LoginEvent.customer_id == customer_id,
                )
            )
            if target_login is None:
                raise ValueError(
                    f"LoginEvent {login_event_id} not found for customer {customer_id}."
                )

        db_rules = {
            row.rule_code: row
            for row in db.scalars(
                select(FraudRule).where(FraudRule.rule_code.in_(selected_codes))
            ).all()
        }

        results: list[RuleEvaluationResult] = []
        for code in selected_codes:
            rule = self._rules[code]
            db_rule = db_rules.get(code)
            raw_params = db_rule.parameters if db_rule is not None else None
            params = rule.resolve_parameters(raw_params)
            rule_name = db_rule.rule_name if db_rule is not None else rule.default_rule_name
            is_enabled = db_rule.is_enabled if db_rule is not None else True

            if not is_enabled:
                results.append(
                    rule.disabled_result(
                        customer_id=customer_id,
                        parameters=params,
                        rule_name=rule_name,
                        related_login_event_id=login_event_id,
                    )
                )
                continue

            results.append(
                rule.evaluate(
                    db,
                    customer_id=customer_id,
                    parameters=params,
                    rule_name=rule_name,
                    login_event_id=login_event_id,
                )
            )

        return results
