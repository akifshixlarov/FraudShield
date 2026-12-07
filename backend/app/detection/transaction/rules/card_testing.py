"""TXN_CARD_TESTING: Flags bursts of small-value attempts across multiple merchants."""

from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any, ClassVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.detection.base import RuleEvaluationResult
from app.detection.transaction.rules.base import BaseTransactionRule
from app.models.transaction import Transaction


class CardTestingRule(BaseTransactionRule):
    """Detect rapid small-amount attempts across multiple merchants or declines."""

    rule_code: ClassVar[str] = "TXN_CARD_TESTING"
    default_rule_name: ClassVar[str] = "Card Testing Pattern"
    default_parameters: ClassVar[dict[str, Any]] = {
        "window_minutes": 15,
        "max_small_amount": 15.0,
        "min_attempts": 3,
        "min_distinct_merchants": 2,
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

        window_minutes = int(parameters["window_minutes"])
        max_small_amount = float(parameters["max_small_amount"])
        min_attempts = int(parameters["min_attempts"])
        min_distinct_merchants = int(parameters["min_distinct_merchants"])
        tx_amount = float(tx.amount)

        window_start = tx.transaction_timestamp - timedelta(minutes=window_minutes)
        window_end = tx.transaction_timestamp

        small_txns = db.scalars(
            select(Transaction)
            .where(
                Transaction.customer_id == customer_id,
                Transaction.transaction_timestamp >= window_start,
                Transaction.transaction_timestamp <= window_end,
                Transaction.amount <= Decimal(str(max_small_amount)),
            )
            .order_by(Transaction.transaction_timestamp.asc())
        ).all()

        attempt_count = len(small_txns)
        distinct_merchants = sorted({t.merchant_name for t in small_txns})
        declined_count = sum(
            1 for t in small_txns if t.transaction_status in {"DECLINED", "REJECTED"}
        )

        matched = (
            tx_amount <= max_small_amount
            and attempt_count >= min_attempts
            and len(distinct_merchants) >= min_distinct_merchants
        )

        explanation = (
            f"Detected {attempt_count} small-value transactions (<= {max_small_amount:.2f}) "
            f"across {len(distinct_merchants)} distinct merchants ({declined_count} declined/rejected) "
            f"within {window_minutes} minutes."
            if matched
            else f"Small-value transaction pattern not met "
            f"(target amount {tx_amount:.2f}, attempts={attempt_count}, "
            f"distinct_merchants={len(distinct_merchants)})."
        )

        return self._build_result(
            matched=matched,
            customer_id=customer_id,
            parameters=parameters,
            rule_name=rule_name,
            transaction=tx,
            explanation=explanation,
            evidence={
                "target_amount": round(tx_amount, 2),
                "max_small_amount": max_small_amount,
                "attempt_count": attempt_count,
                "min_attempts": min_attempts,
                "distinct_merchant_count": len(distinct_merchants),
                "min_distinct_merchants": min_distinct_merchants,
                "distinct_merchants": distinct_merchants,
                "declined_count": declined_count,
                "window_minutes": window_minutes,
                "small_transaction_ids": [str(t.id) for t in small_txns],
            },
        )
