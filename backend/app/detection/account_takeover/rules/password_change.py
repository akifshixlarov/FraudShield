"""ATO_PASSWORD_CHANGE_ACTIVITY rule: evaluate CustomerSecurityEvent with suspicious activity."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any, ClassVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.detection.account_takeover.rules._helpers import (
    ensure_utc,
    get_prior_success_logins,
)
from app.detection.base import (
    BaseDetectionRule,
    InvalidRuleConfigError,
    RuleEvaluationResult,
    utc_now,
)
from app.models.beneficiary import Beneficiary
from app.models.device import Device
from app.models.login_event import LoginEvent
from app.models.security_event import CustomerSecurityEvent
from app.models.transaction import Transaction

OUTBOUND_TX_TYPES = ("BANK_TRANSFER", "ONLINE_PAYMENT")


class PasswordChangeActivityRule(BaseDetectionRule):
    """Detect password/MFA changes accompanied by unfamiliar context or risky follow-up actions."""

    rule_code: ClassVar[str] = "ATO_PASSWORD_CHANGE_ACTIVITY"
    default_rule_name: ClassVar[str] = "Suspicious Post-Password-Change Activity"
    rule_category: ClassVar[str] = "ACCOUNT_TAKEOVER"
    default_parameters: ClassVar[dict[str, Any]] = {
        "window_minutes": 60,
        "event_types": ["PASSWORD_CHANGE", "MFA_CHANGE"],
    }

    def _validate_parameters(self, params: dict[str, Any]) -> None:
        super()._validate_parameters(params)
        window_minutes = params.get("window_minutes")
        if isinstance(window_minutes, bool) or not isinstance(window_minutes, int):
            raise InvalidRuleConfigError(
                f"Parameter 'window_minutes' for {self.rule_code} must be a positive integer."
            )
        event_types = params.get("event_types")
        if (
            not isinstance(event_types, list)
            or not event_types
            or not all(isinstance(item, str) and item.strip() for item in event_types)
        ):
            raise InvalidRuleConfigError(
                f"Parameter 'event_types' for {self.rule_code} must be a non-empty list of strings."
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
        """Evaluate CustomerSecurityEvent records for suspicious post-change activity."""
        resolved_name = rule_name or self.default_rule_name
        window_minutes = int(parameters["window_minutes"])
        event_types = [str(item) for item in parameters["event_types"]]

        related_login: LoginEvent | None = None
        sec_stmt = select(CustomerSecurityEvent).where(
            CustomerSecurityEvent.customer_id == customer_id,
            CustomerSecurityEvent.event_type.in_(event_types),
        )
        if login_event_id is not None:
            related_login = db.scalar(
                select(LoginEvent).where(
                    LoginEvent.id == login_event_id,
                    LoginEvent.customer_id == customer_id,
                )
            )
            if related_login is not None:
                delta = timedelta(minutes=window_minutes)
                sec_stmt = sec_stmt.where(
                    CustomerSecurityEvent.event_timestamp >= related_login.event_timestamp - delta,
                    CustomerSecurityEvent.event_timestamp <= related_login.event_timestamp + delta,
                )

        sec_events = list(
            db.scalars(
                sec_stmt.order_by(
                    CustomerSecurityEvent.event_timestamp.desc(),
                    CustomerSecurityEvent.created_at.desc(),
                )
            ).all()
        )

        if not sec_events:
            return RuleEvaluationResult(
                rule_code=self.rule_code,
                rule_name=resolved_name,
                rule_category=self.rule_category,
                matched=False,
                customer_id=customer_id,
                related_login_event_id=related_login.id if related_login else None,
                detection_timestamp=(
                    ensure_utc(related_login.event_timestamp) if related_login else utc_now()
                ),
                evidence={"security_event_found": False, "event_types": event_types},
                explanation="No matching customer security events found.",
                evaluated_parameters=parameters,
            )

        best_match: dict[str, Any] | None = None
        fallback_eval: dict[str, Any] | None = None

        for sec_event in sec_events:
            evaluation = self._inspect_security_event(db, sec_event, window_minutes)
            if fallback_eval is None:
                fallback_eval = evaluation
            if evaluation["matched"]:
                best_match = evaluation
                break

        selected = best_match or fallback_eval
        assert selected is not None
        sec_event = selected["security_event"]
        sec_ts = ensure_utc(sec_event.event_timestamp)

        return RuleEvaluationResult(
            rule_code=self.rule_code,
            rule_name=resolved_name,
            rule_category=self.rule_category,
            matched=bool(selected["matched"]),
            customer_id=customer_id,
            related_login_event_id=related_login.id if related_login else None,
            related_transaction_id=selected["related_transaction_id"],
            detection_timestamp=sec_ts,
            evidence=selected["evidence"],
            explanation=selected["explanation"],
            evaluated_parameters=parameters,
        )

    def _inspect_security_event(
        self,
        db: Session,
        sec_event: CustomerSecurityEvent,
        window_minutes: int,
    ) -> dict[str, Any]:
        """Inspect a single CustomerSecurityEvent for unfamiliar context or risky follow-up."""
        window_end = sec_event.event_timestamp + timedelta(minutes=window_minutes)

        device_untrusted_or_missing = False
        if sec_event.device_id is None:
            device_untrusted_or_missing = True
        else:
            device = db.get(Device, sec_event.device_id)
            if device is None or not device.is_trusted:
                device_untrusted_or_missing = True

        prior_successes = get_prior_success_logins(
            db,
            customer_id=sec_event.customer_id,
            before_timestamp=sec_event.event_timestamp,
        )
        unfamiliar_ip = bool(prior_successes) and sec_event.ip_address not in {
            item.ip_address for item in prior_successes
        }

        followup_beneficiaries = list(
            db.scalars(
                select(Beneficiary)
                .where(
                    Beneficiary.customer_id == sec_event.customer_id,
                    Beneficiary.created_at >= sec_event.event_timestamp,
                    Beneficiary.created_at <= window_end,
                )
                .order_by(Beneficiary.created_at.asc())
            ).all()
        )
        followup_transactions = list(
            db.scalars(
                select(Transaction)
                .where(
                    Transaction.customer_id == sec_event.customer_id,
                    Transaction.transaction_type.in_(OUTBOUND_TX_TYPES),
                    Transaction.transaction_timestamp >= sec_event.event_timestamp,
                    Transaction.transaction_timestamp <= window_end,
                )
                .order_by(Transaction.amount.desc())
            ).all()
        )

        signals: list[str] = []
        if device_untrusted_or_missing:
            signals.append("performed from an untrusted or missing device")
        if unfamiliar_ip:
            signals.append(f"performed from unfamiliar IP {sec_event.ip_address}")
        if followup_beneficiaries:
            signals.append(
                f"{len(followup_beneficiaries)} new beneficiary(ies) added within {window_minutes} min"
            )
        if followup_transactions:
            signals.append(
                f"{len(followup_transactions)} outbound transfer(s)/payment(s) within {window_minutes} min"
            )

        matched = bool(signals)
        explanation = (
            f"Security event {sec_event.event_type} at {ensure_utc(sec_event.event_timestamp).isoformat()} "
            f"in {sec_event.city}, {sec_event.country_code} is suspicious: {', '.join(signals)}."
            if matched
            else (
                f"Security event {sec_event.event_type} on trusted device/known IP had no suspicious "
                f"follow-up activity within {window_minutes} minutes."
            )
        )

        return {
            "security_event": sec_event,
            "matched": matched,
            "related_transaction_id": (
                followup_transactions[0].id if followup_transactions else None
            ),
            "evidence": {
                "security_event_id": str(sec_event.id),
                "event_type": sec_event.event_type,
                "security_event_timestamp": ensure_utc(sec_event.event_timestamp).isoformat(),
                "ip_address": sec_event.ip_address,
                "country_code": sec_event.country_code,
                "city": sec_event.city,
                "device_id": str(sec_event.device_id) if sec_event.device_id else None,
                "device_untrusted_or_missing": device_untrusted_or_missing,
                "unfamiliar_ip": unfamiliar_ip,
                "followup_beneficiary_ids": [str(b.id) for b in followup_beneficiaries],
                "followup_transaction_ids": [str(t.id) for t in followup_transactions],
                "window_minutes": window_minutes,
            },
            "explanation": explanation,
        }
