"""TXN_VELOCITY: Flags rapid succession of transactions within a short time window."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any, ClassVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.detection.base import RuleEvaluationResult
from app.detection.transaction.rules.base import BaseTransactionRule
from app.models.transaction import Transaction


class VelocityRule(BaseTransactionRule):
    """Count customer transactions within a configurable time window."""

    rule_code: ClassVar[str] = "TXN_VELOCITY"
    default_rule_name: ClassVar[str] = "High Transaction Velocity"
    default_parameters: ClassVar[dict[str, Any]] = {
        "window_minutes": 10,
        "max_transactions": 5,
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
        max_transactions = int(parameters["max_transactions"])
        window_start = tx.transaction_timestamp - timedelta(minutes=window_minutes)
        window_end = tx.transaction_timestamp

        recent_txns = db.scalars(
            select(Transaction)
            .where(
                Transaction.customer_id == customer_id,
                Transaction.transaction_timestamp >= window_start,
                Transaction.transaction_timestamp <= window_end,
            )
            .order_by(Transaction.transaction_timestamp.asc())
        ).all()

        tx_count = len(recent_txns)
        matched = tx_count > max_transactions

        explanation = (
            f"Customer executed {tx_count} transactions within {window_minutes} minutes "
            f"(limit {max_transactions})."
            if matched
            else f"Customer executed {tx_count} transactions within {window_minutes} minutes, "
            f"within limit of {max_transactions}."
        )

        return self._build_result(
            matched=matched,
            customer_id=customer_id,
            parameters=parameters,
            rule_name=rule_name,
            transaction=tx,
            explanation=explanation,
            evidence={
                "transaction_count": tx_count,
                "max_transactions": max_transactions,
                "window_minutes": window_minutes,
                "window_start": window_start.isoformat(),
                "window_end": window_end.isoformat(),
                "recent_transaction_ids": [str(t.id) for t in recent_txns],
            },
        )
