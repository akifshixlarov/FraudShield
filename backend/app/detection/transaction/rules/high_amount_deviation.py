"""TXN_HIGH_AMOUNT_DEVIATION: Flags transactions far above customer baseline."""

from __future__ import annotations

import uuid
from typing import Any, ClassVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.detection.base import RuleEvaluationResult
from app.detection.transaction.rules.base import BaseTransactionRule
from app.models.transaction import Transaction


class HighAmountDeviationRule(BaseTransactionRule):
    """Compare target transaction amount against customer's historical spending baseline."""

    rule_code: ClassVar[str] = "TXN_HIGH_AMOUNT_DEVIATION"
    default_rule_name: ClassVar[str] = "High Amount Deviation"
    default_parameters: ClassVar[dict[str, Any]] = {
        "multiplier": 3.0,
        "min_baseline_count": 3,
        "fallback_threshold": 5000.0,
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

        multiplier = float(parameters["multiplier"])
        min_baseline_count = int(parameters["min_baseline_count"])
        fallback_threshold = float(parameters["fallback_threshold"])
        tx_amount = float(tx.amount)

        prior_amounts_raw = db.scalars(
            select(Transaction.amount).where(
                Transaction.customer_id == customer_id,
                Transaction.id != tx.id,
                Transaction.transaction_timestamp < tx.transaction_timestamp,
                Transaction.transaction_status == "APPROVED",
            )
        ).all()
        prior_amounts = [float(a) for a in prior_amounts_raw]
        baseline_count = len(prior_amounts)

        if baseline_count >= min_baseline_count:
            baseline_avg = sum(prior_amounts) / baseline_count
            threshold = baseline_avg * multiplier
            matched = baseline_avg > 0 and tx_amount > threshold
            used_fallback = False
            explanation = (
                f"Transaction amount {tx_amount:.2f} {tx.currency} exceeds "
                f"{multiplier:.2f}x customer baseline average ({baseline_avg:.2f}, "
                f"threshold {threshold:.2f} across {baseline_count} prior approved transactions)."
                if matched
                else f"Transaction amount {tx_amount:.2f} {tx.currency} is within "
                f"customer baseline threshold {threshold:.2f} "
                f"(avg {baseline_avg:.2f} across {baseline_count} prior approved transactions)."
            )
        else:
            baseline_avg = (
                sum(prior_amounts) / baseline_count if baseline_count > 0 else None
            )
            threshold = fallback_threshold
            matched = tx_amount >= fallback_threshold
            used_fallback = True
            explanation = (
                f"Insufficient prior baseline ({baseline_count} < {min_baseline_count}); "
                f"transaction amount {tx_amount:.2f} {tx.currency} meets/exceeds "
                f"fallback threshold {fallback_threshold:.2f}."
                if matched
                else f"Insufficient prior baseline ({baseline_count} < {min_baseline_count}); "
                f"transaction amount {tx_amount:.2f} {tx.currency} is below "
                f"fallback threshold {fallback_threshold:.2f}."
            )

        return self._build_result(
            matched=matched,
            customer_id=customer_id,
            parameters=parameters,
            rule_name=rule_name,
            transaction=tx,
            explanation=explanation,
            evidence={
                "transaction_amount": round(tx_amount, 2),
                "currency": tx.currency,
                "baseline_count": baseline_count,
                "min_baseline_count": min_baseline_count,
                "baseline_avg": round(baseline_avg, 2) if baseline_avg is not None else None,
                "threshold_amount": round(threshold, 2),
                "used_fallback_threshold": used_fallback,
                "multiplier": multiplier,
            },
        )
