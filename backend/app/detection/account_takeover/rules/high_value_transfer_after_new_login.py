"""ATO_HIGH_VALUE_TRANSFER_AFTER_NEW_LOGIN rule: detect high-value transfer after unfamiliar login."""

from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal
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
from app.models.login_event import LoginEvent
from app.models.transaction import Transaction

TRANSFER_TYPES = ("BANK_TRANSFER", "ONLINE_PAYMENT")
UNFAMILIAR_REASONS = {
    "missing_device",
    "unknown_device",
    "untrusted_device",
    "unseen_device",
    "unfamiliar_ip",
}


class HighValueTransferAfterNewLoginRule(BaseDetectionRule):
    """Detect high-value outbound transfers shortly after a login from a new device or IP."""

    rule_code: ClassVar[str] = "ATO_HIGH_VALUE_TRANSFER_AFTER_NEW_LOGIN"
    default_rule_name: ClassVar[str] = "High-Value Transfer After New Login"
    rule_category: ClassVar[str] = "ACCOUNT_TAKEOVER"
    default_parameters: ClassVar[dict[str, Any]] = {
        "window_minutes": 60,
        "min_amount": 3000.0,
    }

    def _validate_parameters(self, params: dict[str, Any]) -> None:
        super()._validate_parameters(params)
        window_minutes = params.get("window_minutes")
        if isinstance(window_minutes, bool) or not isinstance(window_minutes, int):
            raise InvalidRuleConfigError(
                f"Parameter 'window_minutes' for {self.rule_code} must be a positive integer."
            )
        min_amount = params.get("min_amount")
        if isinstance(min_amount, bool) or not isinstance(min_amount, (int, float)):
            raise InvalidRuleConfigError(
                f"Parameter 'min_amount' for {self.rule_code} must be a positive number."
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
        """Evaluate whether a high-value transfer occurred shortly after an unfamiliar login."""
        resolved_name = rule_name or self.default_rule_name
        window_minutes = int(parameters["window_minutes"])
        min_amount = Decimal(str(parameters["min_amount"]))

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
            reasons = [r for r in classify_login_suspicion(db, login) if r in UNFAMILIAR_REASONS]
            if not reasons:
                continue
            window_end = login.event_timestamp + timedelta(minutes=window_minutes)
            tx = db.scalar(
                select(Transaction)
                .where(
                    Transaction.customer_id == customer_id,
                    Transaction.transaction_type.in_(TRANSFER_TYPES),
                    Transaction.amount >= min_amount,
                    Transaction.transaction_timestamp >= login.event_timestamp,
                    Transaction.transaction_timestamp <= window_end,
                )
                .order_by(Transaction.amount.desc(), Transaction.transaction_timestamp.asc())
                .limit(1)
            )
            if tx is not None:
                tx_ts = ensure_utc(tx.transaction_timestamp)
                login_ts = ensure_utc(login.event_timestamp)
                minutes_after = round((tx_ts - login_ts).total_seconds() / 60.0, 2)
                return RuleEvaluationResult(
                    rule_code=self.rule_code,
                    rule_name=resolved_name,
                    rule_category=self.rule_category,
                    matched=True,
                    customer_id=customer_id,
                    related_transaction_id=tx.id,
                    related_login_event_id=login.id,
                    detection_timestamp=tx_ts,
                    evidence={
                        "login_event_id": str(login.id),
                        "unfamiliar_reasons": reasons,
                        "transaction_id": str(tx.id),
                        "transaction_reference": tx.transaction_reference,
                        "transaction_type": tx.transaction_type,
                        "amount": float(tx.amount),
                        "currency": tx.currency,
                        "min_amount": float(min_amount),
                        "minutes_after_login": minutes_after,
                        "window_minutes": window_minutes,
                    },
                    explanation=(
                        f"High-value {tx.transaction_type} of {tx.amount} {tx.currency} "
                        f"({tx.transaction_reference}) occurred {minutes_after} minutes after "
                        f"an unfamiliar SUCCESS login ({', '.join(reasons)})."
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
                "min_amount": float(min_amount),
                "checked_login_count": len(logins),
            },
            explanation=(
                f"No outbound transfer >= {min_amount} occurred within {window_minutes} minutes "
                "after an unfamiliar device/IP login."
            ),
            evaluated_parameters=parameters,
        )
