"""ATO_FAILED_LOGIN_BURST rule: detect bursts of FAILED or BLOCKED login attempts."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any, ClassVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.detection.account_takeover.rules._helpers import ensure_utc
from app.detection.base import (
    BaseDetectionRule,
    InvalidRuleConfigError,
    RuleEvaluationResult,
    utc_now,
)
from app.models.login_event import LoginEvent

FAILED_STATUSES = ("FAILED", "BLOCKED")


class FailedLoginBurstRule(BaseDetectionRule):
    """Detect repeated FAILED or BLOCKED login attempts within a short time window."""

    rule_code: ClassVar[str] = "ATO_FAILED_LOGIN_BURST"
    default_rule_name: ClassVar[str] = "Failed Login Burst"
    rule_category: ClassVar[str] = "ACCOUNT_TAKEOVER"
    default_parameters: ClassVar[dict[str, Any]] = {
        "window_minutes": 15,
        "min_failed_attempts": 4,
    }

    def _validate_parameters(self, params: dict[str, Any]) -> None:
        super()._validate_parameters(params)
        for key in ("window_minutes", "min_failed_attempts"):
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
        """Evaluate whether failed/blocked login attempts meet the burst threshold."""
        resolved_name = rule_name or self.default_rule_name
        window_minutes = int(parameters["window_minutes"])
        min_failed_attempts = int(parameters["min_failed_attempts"])

        anchor: LoginEvent | None
        if login_event_id is not None:
            anchor = db.scalar(
                select(LoginEvent).where(
                    LoginEvent.id == login_event_id,
                    LoginEvent.customer_id == customer_id,
                )
            )
        else:
            anchor = db.scalar(
                select(LoginEvent)
                .where(
                    LoginEvent.customer_id == customer_id,
                    LoginEvent.authentication_status.in_(FAILED_STATUSES),
                )
                .order_by(LoginEvent.event_timestamp.desc(), LoginEvent.created_at.desc())
                .limit(1)
            )

        if anchor is None:
            return RuleEvaluationResult(
                rule_code=self.rule_code,
                rule_name=resolved_name,
                rule_category=self.rule_category,
                matched=False,
                customer_id=customer_id,
                detection_timestamp=utc_now(),
                evidence={"failed_attempt_count": 0, "min_failed_attempts": min_failed_attempts},
                explanation="No failed or blocked login events found for customer.",
                evaluated_parameters=parameters,
            )

        window_end = anchor.event_timestamp
        window_start = window_end - timedelta(minutes=window_minutes)
        failed_events = list(
            db.scalars(
                select(LoginEvent)
                .where(
                    LoginEvent.customer_id == customer_id,
                    LoginEvent.authentication_status.in_(FAILED_STATUSES),
                    LoginEvent.event_timestamp >= window_start,
                    LoginEvent.event_timestamp <= window_end,
                )
                .order_by(LoginEvent.event_timestamp.asc())
            ).all()
        )

        attempt_count = len(failed_events)
        matched = attempt_count >= min_failed_attempts
        distinct_ips = sorted({ev.ip_address for ev in failed_events})
        statuses = [ev.authentication_status for ev in failed_events]
        detection_ts = ensure_utc(window_end)

        explanation = (
            f"Detected {attempt_count} failed/blocked login attempts within {window_minutes} minutes "
            f"(threshold >= {min_failed_attempts}) from {len(distinct_ips)} IP(s)."
            if matched
            else (
                f"Observed {attempt_count} failed/blocked login attempts within {window_minutes} minutes, "
                f"below threshold of {min_failed_attempts}."
            )
        )

        return RuleEvaluationResult(
            rule_code=self.rule_code,
            rule_name=resolved_name,
            rule_category=self.rule_category,
            matched=matched,
            customer_id=customer_id,
            related_login_event_id=anchor.id,
            detection_timestamp=detection_ts,
            evidence={
                "failed_attempt_count": attempt_count,
                "min_failed_attempts": min_failed_attempts,
                "window_minutes": window_minutes,
                "window_start": ensure_utc(window_start).isoformat(),
                "window_end": detection_ts.isoformat(),
                "distinct_ips": distinct_ips,
                "statuses": statuses,
                "event_ids": [str(ev.id) for ev in failed_events],
            },
            explanation=explanation,
            evaluated_parameters=parameters,
        )
