"""ATO_GEO_ANOMALY rule: detect country changes across logins or unusual login countries."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any, ClassVar

from sqlalchemy import select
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
from app.models.login_event import LoginEvent


class GeoAnomalyRule(BaseDetectionRule):
    """Detect rapid country changes between logins or logins from an unusual country."""

    rule_code: ClassVar[str] = "ATO_GEO_ANOMALY"
    default_rule_name: ClassVar[str] = "Login Geographic Anomaly"
    rule_category: ClassVar[str] = "ACCOUNT_TAKEOVER"
    default_parameters: ClassVar[dict[str, Any]] = {
        "lookback_days": 30,
        "impossible_travel_minutes": 120,
    }

    def _validate_parameters(self, params: dict[str, Any]) -> None:
        super()._validate_parameters(params)
        for key in ("lookback_days", "impossible_travel_minutes"):
            val = params.get(key)
            if isinstance(val, bool) or not isinstance(val, int):
                raise InvalidRuleConfigError(
                    f"Parameter '{key}' for {self.rule_code} must be a positive integer."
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
        """Evaluate whether the target login exhibits rapid country change or unusual country."""
        resolved_name = rule_name or self.default_rule_name
        lookback_days = int(parameters["lookback_days"])
        impossible_travel_minutes = int(parameters["impossible_travel_minutes"])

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

        target_ts = ensure_utc(target.event_timestamp)
        travel_window_start = target.event_timestamp - timedelta(minutes=impossible_travel_minutes)
        recent_diff_country = db.scalar(
            select(LoginEvent)
            .where(
                LoginEvent.customer_id == customer_id,
                LoginEvent.id != target.id,
                LoginEvent.event_timestamp >= travel_window_start,
                LoginEvent.event_timestamp < target.event_timestamp,
                LoginEvent.country_code != target.country_code,
            )
            .order_by(LoginEvent.event_timestamp.desc())
            .limit(1)
        )

        baseline_since = target.event_timestamp - timedelta(days=lookback_days)
        prior_successes = get_prior_success_logins(
            db,
            customer_id=customer_id,
            before_timestamp=target.event_timestamp,
            exclude_login_id=target.id,
            since_timestamp=baseline_since,
        )
        baseline_countries = sorted({item.country_code for item in prior_successes})
        unusual_country = bool(baseline_countries) and target.country_code not in baseline_countries
        impossible_travel = recent_diff_country is not None
        matched = impossible_travel or unusual_country

        minutes_elapsed: float | None = None
        if recent_diff_country is not None:
            delta = target_ts - ensure_utc(recent_diff_country.event_timestamp)
            minutes_elapsed = round(delta.total_seconds() / 60.0, 2)

        reasons: list[str] = []
        if recent_diff_country is not None:
            reasons.append(
                f"country changed from {recent_diff_country.country_code} to {target.country_code} "
                f"within {minutes_elapsed} minutes (limit {impossible_travel_minutes} min)"
            )
        if unusual_country:
            reasons.append(
                f"country {target.country_code} is absent from {lookback_days}-day baseline "
                f"({', '.join(baseline_countries)})"
            )

        explanation = (
            f"Geographic anomaly detected for login in {target.city}, {target.country_code}: "
            + "; ".join(reasons)
            + "."
            if matched
            else (
                f"Login in {target.city}, {target.country_code} is consistent with customer's "
                "geographic history."
            )
        )

        return RuleEvaluationResult(
            rule_code=self.rule_code,
            rule_name=resolved_name,
            rule_category=self.rule_category,
            matched=matched,
            customer_id=customer_id,
            related_login_event_id=target.id,
            detection_timestamp=target_ts,
            evidence={
                "login_event_id": str(target.id),
                "current_country_code": target.country_code,
                "current_city": target.city,
                "impossible_travel_detected": impossible_travel,
                "unusual_country_detected": unusual_country,
                "previous_login_event_id": (
                    str(recent_diff_country.id) if recent_diff_country is not None else None
                ),
                "previous_country_code": (
                    recent_diff_country.country_code if recent_diff_country is not None else None
                ),
                "previous_city": recent_diff_country.city if recent_diff_country is not None else None,
                "minutes_since_previous_login": minutes_elapsed,
                "baseline_countries": baseline_countries,
                "lookback_days": lookback_days,
                "impossible_travel_minutes": impossible_travel_minutes,
            },
            explanation=explanation,
            evaluated_parameters=parameters,
        )
