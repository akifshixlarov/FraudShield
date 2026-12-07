"""TXN_GEO_ANOMALY: Flags country changes within an impossible-travel interval."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any, ClassVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.detection.base import RuleEvaluationResult
from app.detection.transaction.rules.base import BaseTransactionRule
from app.models.transaction import Transaction


class GeoAnomalyRule(BaseTransactionRule):
    """Detect country changes within a short configurable time interval."""

    rule_code: ClassVar[str] = "TXN_GEO_ANOMALY"
    default_rule_name: ClassVar[str] = "Transaction Geographic Anomaly"
    default_parameters: ClassVar[dict[str, Any]] = {
        "lookback_days": 30,
        "impossible_travel_minutes": 120,
    }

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
        tx = self._load_target_transaction(
            db, customer_id=customer_id, transaction_id=transaction_id
        )
        if tx is None:
            return self._missing_transaction_result(
                customer_id=customer_id,
                parameters=parameters,
                rule_name=rule_name,
                transaction_id=transaction_id,
            )

        lookback_days = int(parameters["lookback_days"])
        impossible_travel_minutes = float(parameters["impossible_travel_minutes"])
        lookback_start = tx.transaction_timestamp - timedelta(days=lookback_days)

        prior_txns = db.scalars(
            select(Transaction)
            .where(
                Transaction.customer_id == customer_id,
                Transaction.id != tx.id,
                Transaction.transaction_timestamp < tx.transaction_timestamp,
                Transaction.transaction_timestamp >= lookback_start,
            )
            .order_by(Transaction.transaction_timestamp.desc())
        ).all()

        if not prior_txns:
            return self._build_result(
                matched=False,
                customer_id=customer_id,
                parameters=parameters,
                rule_name=rule_name,
                transaction=tx,
                explanation="No prior transactions in lookback window for geographic comparison.",
                evidence={
                    "current_country": tx.country_code,
                    "current_city": tx.city,
                    "prior_transaction_count": 0,
                    "lookback_days": lookback_days,
                },
            )

        impossible_travel_match: Transaction | None = None
        min_diff_minutes: float | None = None
        for prior in prior_txns:
            if prior.country_code != tx.country_code:
                diff_minutes = (
                    tx.transaction_timestamp - prior.transaction_timestamp
                ).total_seconds() / 60.0
                if min_diff_minutes is None or diff_minutes < min_diff_minutes:
                    min_diff_minutes = diff_minutes
                if diff_minutes <= impossible_travel_minutes:
                    impossible_travel_match = prior
                    break

        matched = impossible_travel_match is not None
        if matched and impossible_travel_match is not None:
            elapsed = (
                tx.transaction_timestamp - impossible_travel_match.transaction_timestamp
            ).total_seconds() / 60.0
            explanation = (
                f"Transaction in {tx.country_code} ({tx.city}) occurred {elapsed:.1f} minutes "
                f"after transaction in {impossible_travel_match.country_code} "
                f"({impossible_travel_match.city}), within impossible-travel window "
                f"of {impossible_travel_minutes:.0f} minutes."
            )
        else:
            explanation = (
                f"No impossible-travel country change detected for {tx.country_code} "
                f"within {impossible_travel_minutes:.0f} minutes."
            )

        return self._build_result(
            matched=matched,
            customer_id=customer_id,
            parameters=parameters,
            rule_name=rule_name,
            transaction=tx,
            explanation=explanation,
            evidence={
                "current_country": tx.country_code,
                "current_city": tx.city,
                "prior_transaction_count": len(prior_txns),
                "impossible_travel_minutes": impossible_travel_minutes,
                "lookback_days": lookback_days,
                "closest_different_country_minutes": (
                    round(min_diff_minutes, 2) if min_diff_minutes is not None else None
                ),
                "conflicting_transaction_id": (
                    str(impossible_travel_match.id) if impossible_travel_match else None
                ),
                "conflicting_country": (
                    impossible_travel_match.country_code if impossible_travel_match else None
                ),
                "conflicting_city": (
                    impossible_travel_match.city if impossible_travel_match else None
                ),
            },
        )
