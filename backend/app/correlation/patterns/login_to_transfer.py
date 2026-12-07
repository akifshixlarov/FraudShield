"""CORR_SUSPICIOUS_LOGIN_TO_TRANSFER correlation pattern."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import timedelta
from decimal import Decimal
from typing import ClassVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.correlation.base import (
    BaseCorrelationPattern,
    CorrelationPatternResult,
    ensure_utc,
    matched_results_for_customer,
)
from app.detection.base import RuleEvaluationResult
from app.models.beneficiary import Beneficiary
from app.models.device import Device
from app.models.login_event import LoginEvent
from app.models.transaction import Transaction

SUSPICIOUS_LOGIN_RULE_CODES = frozenset(
    {
        "ATO_NEW_DEVICE",
        "ATO_NEW_IP",
        "ATO_GEO_ANOMALY",
        "ATO_NEW_BENEFICIARY_AFTER_LOGIN",
        "ATO_HIGH_VALUE_TRANSFER_AFTER_NEW_LOGIN",
    }
)
HIGH_VALUE_TX_RULE_CODES = frozenset({"TXN_NEW_BENEFICIARY", "TXN_HIGH_AMOUNT_DEVIATION"})
TRANSFER_TX_TYPES = ("BANK_TRANSFER", "ONLINE_PAYMENT")
FAILED_LOGIN_STATUSES = ("FAILED", "BLOCKED")
DEFAULT_HIGH_VALUE_THRESHOLD = Decimal("1000.00")


class SuspiciousLoginToTransferPattern(BaseCorrelationPattern):
    """Correlate suspicious login, new beneficiary creation, and high-value transfer."""

    pattern_code: ClassVar[str] = "CORR_SUSPICIOUS_LOGIN_TO_TRANSFER"
    pattern_name: ClassVar[str] = "Suspicious Login to Beneficiary & High-Value Transfer"
    default_window_minutes: ClassVar[int] = 120

    def evaluate(
        self,
        db: Session,
        *,
        customer_id: uuid.UUID,
        detection_results: Sequence[RuleEvaluationResult],
        window_minutes: int,
    ) -> CorrelationPatternResult:
        """Correlate suspicious login -> new beneficiary -> high-value transfer for customer_id."""
        customer_matches = matched_results_for_customer(detection_results, customer_id)
        flagged_login_rules: dict[uuid.UUID, list[str]] = {}
        flagged_tx_rules: dict[uuid.UUID, list[str]] = {}

        for res in customer_matches:
            if res.rule_code in SUSPICIOUS_LOGIN_RULE_CODES and res.related_login_event_id:
                flagged_login_rules.setdefault(res.related_login_event_id, []).append(res.rule_code)
            if res.rule_code in HIGH_VALUE_TX_RULE_CODES and res.related_transaction_id:
                flagged_tx_rules.setdefault(res.related_transaction_id, []).append(res.rule_code)

        success_logins = list(
            db.scalars(
                select(LoginEvent)
                .where(
                    LoginEvent.customer_id == customer_id,
                    LoginEvent.authentication_status == "SUCCESS",
                )
                .order_by(LoginEvent.event_timestamp.desc(), LoginEvent.created_at.desc())
            ).all()
        )
        if not success_logins:
            return self.build_result(
                customer_id=customer_id,
                matched=False,
                window_minutes=window_minutes,
                evidence={"suspicious_login_found": False},
                explanation="No SUCCESS login events found for customer.",
            )

        beneficiaries = list(
            db.scalars(
                select(Beneficiary)
                .where(Beneficiary.customer_id == customer_id)
                .order_by(Beneficiary.created_at.asc())
            ).all()
        )
        transactions = list(
            db.scalars(
                select(Transaction)
                .where(Transaction.customer_id == customer_id)
                .order_by(Transaction.transaction_timestamp.asc())
            ).all()
        )
        if not beneficiaries or not transactions:
            return self.build_result(
                customer_id=customer_id,
                matched=False,
                window_minutes=window_minutes,
                evidence={
                    "beneficiary_count": len(beneficiaries),
                    "transaction_count": len(transactions),
                },
                explanation=(
                    "Customer lacks both beneficiaries and transactions required for "
                    "login-to-transfer correlation."
                ),
            )

        failed_logins = list(
            db.scalars(
                select(LoginEvent)
                .where(
                    LoginEvent.customer_id == customer_id,
                    LoginEvent.authentication_status.in_(FAILED_LOGIN_STATUSES),
                )
                .order_by(LoginEvent.event_timestamp.asc())
            ).all()
        )
        devices_by_id = {
            dev.id: dev
            for dev in db.scalars(select(Device).where(Device.customer_id == customer_id)).all()
        }

        delta = timedelta(minutes=window_minutes)
        for login in success_logins:
            login_ts = ensure_utc(login.event_timestamp)
            reasons: list[str] = []

            if login.id in flagged_login_rules:
                reasons.extend(flagged_login_rules[login.id])
            if login.device_id is None:
                reasons.append("missing_device")
            else:
                device = devices_by_id.get(login.device_id)
                if device is None or not device.is_trusted:
                    reasons.append("untrusted_device")

            prior_failed = [
                ev
                for ev in failed_logins
                if login_ts - delta <= ensure_utc(ev.event_timestamp) <= login_ts
            ]
            if prior_failed:
                reasons.append("failed_then_success_login")

            if not reasons:
                continue

            window_end = login_ts + delta
            window_bens = [
                ben
                for ben in beneficiaries
                if login_ts <= ensure_utc(ben.created_at) <= window_end
            ]
            if not window_bens:
                continue

            ben_ids_in_window = {ben.id for ben in window_bens}
            qualifying_txs = [
                tx
                for tx in transactions
                if login_ts <= ensure_utc(tx.transaction_timestamp) <= window_end
                and (
                    tx.id in flagged_tx_rules
                    or (
                        tx.transaction_type in TRANSFER_TX_TYPES
                        and (
                            tx.beneficiary_id in ben_ids_in_window
                            or tx.amount >= DEFAULT_HIGH_VALUE_THRESHOLD
                        )
                    )
                )
            ]
            if not qualifying_txs:
                continue

            matched_rules: list[str] = list(flagged_login_rules.get(login.id, []))
            for tx in qualifying_txs:
                matched_rules.extend(flagged_tx_rules.get(tx.id, []))

            for res in customer_matches:
                if res.related_login_event_id == login.id or res.related_transaction_id in {
                    tx.id for tx in qualifying_txs
                }:
                    matched_rules.append(res.rule_code)

            login_ids = [login.id, *(ev.id for ev in prior_failed)]
            tx_ids = [tx.id for tx in qualifying_txs]
            ben_ids = [ben.id for ben in window_bens]
            latest_ts = max(
                [login_ts]
                + [ensure_utc(ben.created_at) for ben in window_bens]
                + [ensure_utc(tx.transaction_timestamp) for tx in qualifying_txs]
            )
            max_amount = max(tx.amount for tx in qualifying_txs)

            return self.build_result(
                customer_id=customer_id,
                matched=True,
                window_minutes=window_minutes,
                matched_rule_codes=matched_rules,
                source_transaction_ids=tx_ids,
                source_login_event_ids=login_ids,
                source_beneficiary_ids=ben_ids,
                evidence={
                    "login_event_id": str(login.id),
                    "login_timestamp": login_ts.isoformat(),
                    "login_suspicion_reasons": sorted(set(reasons)),
                    "prior_failed_login_count": len(prior_failed),
                    "new_beneficiary_count": len(window_bens),
                    "high_value_transfer_count": len(qualifying_txs),
                    "max_transfer_amount": str(max_amount),
                    "window_start": login_ts.isoformat(),
                    "window_end": window_end.isoformat(),
                },
                explanation=(
                    f"Correlated suspicious login ({', '.join(sorted(set(reasons)))}) followed by "
                    f"{len(window_bens)} new beneficiary record(s) and {len(qualifying_txs)} "
                    f"high-value transfer(s) (max amount {max_amount}) within {window_minutes} minutes."
                ),
                correlation_timestamp=latest_ts,
            )

        return self.build_result(
            customer_id=customer_id,
            matched=False,
            window_minutes=window_minutes,
            evidence={"suspicious_login_count": len(success_logins)},
            explanation=(
                f"No suspicious login -> new beneficiary -> high-value transfer chain found "
                f"within {window_minutes} minutes."
            ),
        )
