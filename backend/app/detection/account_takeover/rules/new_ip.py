"""ATO_NEW_IP rule: detect SUCCESS login from an unfamiliar IP address."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any, ClassVar

from sqlalchemy.orm import Session

from app.detection.account_takeover.rules._helpers import (
    ensure_utc,
    get_prior_success_logins,
    resolve_target_login_event,
)
from app.detection.base import (
    BaseDetectionRule,
    InvalidRuleConfigError,
    RuleEvaluationResult,
    utc_now,
)


class NewIPRule(BaseDetectionRule):
    """Detect successful login from an IP address absent from recent login history."""

    rule_code: ClassVar[str] = "ATO_NEW_IP"
    default_rule_name: ClassVar[str] = "Login from Unfamiliar IP Address"
    rule_category: ClassVar[str] = "ACCOUNT_TAKEOVER"
    default_parameters: ClassVar[dict[str, Any]] = {"lookback_days": 30}

    def _validate_parameters(self, params: dict[str, Any]) -> None:
        super()._validate_parameters(params)
        lookback_days = params.get("lookback_days")
        if isinstance(lookback_days, bool) or not isinstance(lookback_days, int):
            raise InvalidRuleConfigError(
                f"Parameter 'lookback_days' for {self.rule_code} must be a positive integer."
            )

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
        """Evaluate whether the target SUCCESS login originated from an unfamiliar IP."""
        resolved_name = rule_name or self.default_rule_name
        lookback_days = int(parameters["lookback_days"])
        target = resolve_target_login_event(
            db,
            customer_id=customer_id,
            login_event_id=login_event_id,
            prefer_success=True,
        )

        if target is None:
            return RuleEvaluationResult(
                rule_code=self.rule_code,
                rule_name=resolved_name,
                rule_category=self.rule_category,
                matched=False,
                customer_id=customer_id,
                detection_timestamp=utc_now(),
                evidence={"login_event_found": False},
                explanation="No login events found for customer.",
                evaluated_parameters=parameters,
            )

        event_ts = ensure_utc(target.event_timestamp)
        if target.authentication_status != "SUCCESS":
            return RuleEvaluationResult(
                rule_code=self.rule_code,
                rule_name=resolved_name,
                rule_category=self.rule_category,
                matched=False,
                customer_id=customer_id,
                related_login_event_id=target.id,
                detection_timestamp=event_ts,
                evidence={
                    "login_event_id": str(target.id),
                    "authentication_status": target.authentication_status,
                },
                explanation=(
                    f"Login event {target.id} has status '{target.authentication_status}' "
                    "(rule applies only to SUCCESS logins)."
                ),
                evaluated_parameters=parameters,
            )

        since_ts = target.event_timestamp - timedelta(days=lookback_days)
        prior_successes = get_prior_success_logins(
            db,
            customer_id=customer_id,
            before_timestamp=target.event_timestamp,
            exclude_login_id=target.id,
            since_timestamp=since_ts,
        )

        if not prior_successes:
            return RuleEvaluationResult(
                rule_code=self.rule_code,
                rule_name=resolved_name,
                rule_category=self.rule_category,
                matched=False,
                customer_id=customer_id,
                related_login_event_id=target.id,
                detection_timestamp=event_ts,
                evidence={
                    "login_event_id": str(target.id),
                    "ip_address": target.ip_address,
                    "lookback_days": lookback_days,
                    "prior_success_login_count": 0,
                    "insufficient_history": True,
                },
                explanation=(
                    f"Insufficient prior SUCCESS login history in the last {lookback_days} days "
                    f"to classify IP {target.ip_address} as unfamiliar."
                ),
                evaluated_parameters=parameters,
            )

        known_ips = sorted({item.ip_address for item in prior_successes})
        is_unfamiliar = target.ip_address not in known_ips

        explanation = (
            f"Successful login from {target.ip_address} ({target.city}, {target.country_code}) "
            f"has not been seen in {len(prior_successes)} prior SUCCESS logins over the past "
            f"{lookback_days} days."
            if is_unfamiliar
            else (
                f"Login IP {target.ip_address} matches customer's prior SUCCESS login history "
                f"({len(known_ips)} known IP(s) in {lookback_days} days)."
            )
        )

        return RuleEvaluationResult(
            rule_code=self.rule_code,
            rule_name=resolved_name,
            rule_category=self.rule_category,
            matched=is_unfamiliar,
            customer_id=customer_id,
            related_login_event_id=target.id,
            detection_timestamp=event_ts,
            evidence={
                "login_event_id": str(target.id),
                "ip_address": target.ip_address,
                "country_code": target.country_code,
                "city": target.city,
                "lookback_days": lookback_days,
                "prior_success_login_count": len(prior_successes),
                "known_ip_count": len(known_ips),
                "insufficient_history": False,
            },
            explanation=explanation,
            evaluated_parameters=parameters,
        )
