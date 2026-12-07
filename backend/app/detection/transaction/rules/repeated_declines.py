"""TXN_REPEATED_DECLINES: Flags multiple declined/rejected transactions in a short window."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any, ClassVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.detection.base import RuleEvaluationResult
from app.detection.transaction.rules.base import BaseTransactionRule
from app.models.transaction import Transaction

DECLINED_STATUSES = ("DECLINED", "REJECTED")


class RepeatedDeclinesRule(BaseTransactionRule):
    """Detect >= min_declines declined/rejected transactions within window_minutes."""

    rule_code: ClassVar[str] = "TXN_REPEATED_DECLINES"
    default_rule_name: ClassVar[str] = "Repeated Transaction Declines"
    default_parameters: ClassVar[dict[str, Any]] = {
        "window_minutes": 30,
        "min_declines": 3,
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
        min_declines = int(parameters["min_declines"])
        window_start = tx.transaction_timestamp - timedelta(minutes=window_minutes)
        window_end = tx.transaction_timestamp

        declined_txns = db.scalars(
            select(Transaction)
            .where(
                Transaction.customer_id == customer_id,
                Transaction.transaction_timestamp >= window_start,
                Transaction.transaction_timestamp <= window_end,
                Transaction.transaction_status.in_(DECLINED_STATUSES),
            )
            .order_by(Transaction.transaction_timestamp.asc())
        ).all()

        declined_count = len(declined_txns)
        is_target_declined = tx.transaction_status in DECLINED_STATUSES
        matched = is_target_declined and declined_count >= min_declines

        explanation = (
            f"Customer recorded {declined_count} declined/rejected transactions "
            f"within {window_minutes} minutes (threshold >= {min_declines})."
            if matched
            else f"Repeated declines threshold not met (target_status={tx.transaction_status}, "
            f"declined_count={declined_count}, min_declines={min_declines})."
        )

        return self._build_result(
            matched=matched,
            customer_id=customer_id,
            parameters=parameters,
            rule_name=rule_name,
            transaction=tx,
            explanation=explanation,
            evidence={
                "target_status": tx.transaction_status,
                "declined_count": declined_count,
                "min_declines": min_declines,
                "window_minutes": window_minutes,
                "window_start": window_start.isoformat(),
                "window_end": window_end.isoformat(),
                "declined_transaction_ids": [str(t.id) for t in declined_txns],
            },
        )
