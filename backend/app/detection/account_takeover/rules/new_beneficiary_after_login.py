"""ATO_NEW_BENEFICIARY_AFTER_LOGIN rule: detect new beneficiary added after suspicious login."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any, ClassVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.detection.account_takeover.rules._helpers import (
    classify_login_suspicion,
    ensure_utc,
)
from app.detection.base import (
    BaseDetectionRule,
    InvalidRuleConfigError,
    RuleEvaluationResult,
    utc_now,
)
from app.models.beneficiary import Beneficiary
from app.models.login_event import LoginEvent


class NewBeneficiaryAfterLoginRule(BaseDetectionRule):
    """Detect a new transfer beneficiary created shortly after a suspicious SUCCESS login."""

    rule_code: ClassVar[str] = "ATO_NEW_BENEFICIARY_AFTER_LOGIN"
    default_rule_name: ClassVar[str] = "New Beneficiary Added After Suspicious Login"
    rule_category: ClassVar[str] = "ACCOUNT_TAKEOVER"
    default_parameters: ClassVar[dict[str, Any]] = {"window_minutes": 60}

    def _validate_parameters(self, params: dict[str, Any]) -> None:
        super()._validate_parameters(params)
        window_minutes = params.get("window_minutes")
        if isinstance(window_minutes, bool) or not isinstance(window_minutes, int):
            raise InvalidRuleConfigError(
                f"Parameter 'window_minutes' for {self.rule_code} must be a positive integer."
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
        """Evaluate whether a beneficiary was added within window_minutes after a suspicious login."""
        resolved_name = rule_name or self.default_rule_name
        window_minutes = int(parameters["window_minutes"])

        stmt = select(LoginEvent).where(
            LoginEvent.customer_id == customer_id,
            LoginEvent.authentication_status == "SUCCESS",
        )
        if login_event_id is not None:
            stmt = stmt.where(LoginEvent.id == login_event_id)
        logins = list(
            db.scalars(
                stmt.order_by(LoginEvent.event_timestamp.desc(), LoginEvent.created_at.desc())
            ).all()
        )

        if not logins:
            return RuleEvaluationResult(
                rule_code=self.rule_code,
                rule_name=resolved_name,
                rule_category=self.rule_category,
                matched=False,
                customer_id=customer_id,
                related_login_event_id=login_event_id,
                detection_timestamp=utc_now(),
                evidence={"success_login_found": False},
                explanation="No eligible SUCCESS login events found for customer.",
                evaluated_parameters=parameters,
            )

        for login in logins:
            reasons = classify_login_suspicion(db, login)
            if not reasons:
                continue
            window_end = login.event_timestamp + timedelta(minutes=window_minutes)
            beneficiary = db.scalar(
                select(Beneficiary)
                .where(
                    Beneficiary.customer_id == customer_id,
                    Beneficiary.created_at >= login.event_timestamp,
                    Beneficiary.created_at <= window_end,
                )
                .order_by(Beneficiary.created_at.asc())
                .limit(1)
            )
            if beneficiary is not None:
                ben_ts = ensure_utc(beneficiary.created_at)
                login_ts = ensure_utc(login.event_timestamp)
                minutes_after = round((ben_ts - login_ts).total_seconds() / 60.0, 2)
                return RuleEvaluationResult(
                    rule_code=self.rule_code,
                    rule_name=resolved_name,
                    rule_category=self.rule_category,
                    matched=True,
                    customer_id=customer_id,
                    related_login_event_id=login.id,
                    detection_timestamp=ben_ts,
                    evidence={
                        "login_event_id": str(login.id),
                        "suspicion_reasons": reasons,
                        "beneficiary_id": str(beneficiary.id),
                        "beneficiary_reference": beneficiary.beneficiary_reference,
                        "beneficiary_name": beneficiary.beneficiary_name,
                        "bank_name": beneficiary.bank_name,
                        "beneficiary_country_code": beneficiary.country_code,
                        "minutes_after_login": minutes_after,
                        "window_minutes": window_minutes,
                    },
                    explanation=(
                        f"New beneficiary '{beneficiary.beneficiary_name}' ({beneficiary.bank_name}) "
                        f"was added {minutes_after} minutes after a suspicious SUCCESS login "
                        f"({', '.join(reasons)})."
                    ),
                    evaluated_parameters=parameters,
                )

        latest = logins[0]
        return RuleEvaluationResult(
            rule_code=self.rule_code,
            rule_name=resolved_name,
            rule_category=self.rule_category,
            matched=False,
            customer_id=customer_id,
            related_login_event_id=latest.id,
            detection_timestamp=ensure_utc(latest.event_timestamp),
            evidence={
                "login_event_id": str(latest.id),
                "window_minutes": window_minutes,
                "checked_login_count": len(logins),
            },
            explanation=(
                f"No new beneficiary was added within {window_minutes} minutes after any "
                "suspicious SUCCESS login."
            ),
            evaluated_parameters=parameters,
        )
