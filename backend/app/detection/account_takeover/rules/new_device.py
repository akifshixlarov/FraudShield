"""ATO_NEW_DEVICE rule: detect SUCCESS login from an untrusted or unseen device."""

from __future__ import annotations

import uuid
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
from app.models.device import Device


class NewDeviceRule(BaseDetectionRule):
    """Detect successful authentication from a new or untrusted device."""

    rule_code: ClassVar[str] = "ATO_NEW_DEVICE"
    default_rule_name: ClassVar[str] = "Login from New or Untrusted Device"
    rule_category: ClassVar[str] = "ACCOUNT_TAKEOVER"
    default_parameters: ClassVar[dict[str, Any]] = {"require_trusted": True}

    def _validate_parameters(self, params: dict[str, Any]) -> None:
        super()._validate_parameters(params)
        if not isinstance(params.get("require_trusted"), bool):
            raise InvalidRuleConfigError(
                f"Parameter 'require_trusted' for {self.rule_code} must be a boolean."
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
        """Evaluate whether the target SUCCESS login used an untrusted or unseen device."""
        resolved_name = rule_name or self.default_rule_name
        require_trusted = bool(parameters["require_trusted"])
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

        if target.device_id is None:
            return RuleEvaluationResult(
                rule_code=self.rule_code,
                rule_name=resolved_name,
                rule_category=self.rule_category,
                matched=True,
                customer_id=customer_id,
                related_login_event_id=target.id,
                detection_timestamp=event_ts,
                evidence={
                    "login_event_id": str(target.id),
                    "device_id": None,
                    "reason": "missing_device_id",
                    "ip_address": target.ip_address,
                    "country_code": target.country_code,
                    "city": target.city,
                },
                explanation=(
                    f"Successful login from {target.city}, {target.country_code} ({target.ip_address}) "
                    "had no associated device fingerprint."
                ),
                evaluated_parameters=parameters,
            )

        device = db.get(Device, target.device_id)
        prior_successes = get_prior_success_logins(
            db,
            customer_id=customer_id,
            before_timestamp=target.event_timestamp,
            exclude_login_id=target.id,
        )
        seen_in_prior = any(item.device_id == target.device_id for item in prior_successes)
        is_trusted = device.is_trusted if device is not None else False
        untrusted_trigger = require_trusted and not is_trusted
        unseen_trigger = not seen_in_prior
        matched = untrusted_trigger or unseen_trigger

        reasons: list[str] = []
        if device is None:
            reasons.append("device record not found")
        elif untrusted_trigger:
            reasons.append("device is marked untrusted")
        if unseen_trigger:
            reasons.append("device has not been seen in prior SUCCESS logins")

        explanation = (
            f"Successful login from {target.city}, {target.country_code} ({target.ip_address}) "
            f"triggered ATO_NEW_DEVICE because {', and '.join(reasons)}."
            if matched
            else (
                f"Successful login used trusted device {device.device_reference} "
                "previously seen in customer's SUCCESS login history."
            )
        )

        return RuleEvaluationResult(
            rule_code=self.rule_code,
            rule_name=resolved_name,
            rule_category=self.rule_category,
            matched=matched,
            customer_id=customer_id,
            related_login_event_id=target.id,
            detection_timestamp=event_ts,
            evidence={
                "login_event_id": str(target.id),
                "device_id": str(target.device_id),
                "device_reference": device.device_reference if device is not None else None,
                "is_trusted": is_trusted,
                "require_trusted": require_trusted,
                "seen_in_prior_success_logins": seen_in_prior,
                "prior_success_login_count": len(prior_successes),
                "ip_address": target.ip_address,
                "country_code": target.country_code,
                "city": target.city,
            },
            explanation=explanation,
            evaluated_parameters=parameters,
        )
