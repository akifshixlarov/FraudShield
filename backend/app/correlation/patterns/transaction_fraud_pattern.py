"""CORR_TRANSACTION_FRAUD_PATTERN correlation pattern."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import timedelta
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
from app.models.transaction import Transaction


class TransactionFraudPattern(BaseCorrelationPattern):
    """Correlate 2+ distinct TRANSACTION detection signals within a UTC time window."""

    pattern_code: ClassVar[str] = "CORR_TRANSACTION_FRAUD_PATTERN"
    pattern_name: ClassVar[str] = "Multi-Signal Transaction Fraud Pattern"
    default_window_minutes: ClassVar[int] = 60

    def evaluate(
        self,
        db: Session,
        *,
        customer_id: uuid.UUID,
        detection_results: Sequence[RuleEvaluationResult],
        window_minutes: int,
    ) -> CorrelationPatternResult:
        """Correlate 2+ distinct TRANSACTION rule signals on real DB transactions."""
        tx_matches = [
            res
            for res in matched_results_for_customer(detection_results, customer_id)
            if res.rule_category == "TRANSACTION" and res.related_transaction_id is not None
        ]
        if not tx_matches:
            return self.build_result(
                customer_id=customer_id,
                matched=False,
                window_minutes=window_minutes,
                evidence={"matched_transaction_signal_count": 0},
                explanation="No matched TRANSACTION rule signals with transaction IDs for customer.",
            )

        candidate_tx_ids = {
            res.related_transaction_id
            for res in tx_matches
            if res.related_transaction_id is not None
        }
        tx_rows = list(
            db.scalars(
                select(Transaction).where(
                    Transaction.customer_id == customer_id,
                    Transaction.id.in_(candidate_tx_ids),
                )
            ).all()
        )
        tx_by_id = {tx.id: tx for tx in tx_rows}

        verified_signals: list[tuple[RuleEvaluationResult, Transaction]] = [
            (res, tx_by_id[res.related_transaction_id])
            for res in tx_matches
            if res.related_transaction_id in tx_by_id
        ]
        if not verified_signals:
            return self.build_result(
                customer_id=customer_id,
                matched=False,
                window_minutes=window_minutes,
                evidence={"verified_transaction_count": 0},
                explanation="No matched TRANSACTION signals mapped to real customer transactions.",
            )

        unique_end_timestamps = sorted(
            {ensure_utc(tx.transaction_timestamp) for _, tx in verified_signals},
            reverse=True,
        )
        delta = timedelta(minutes=window_minutes)

        for end_ts in unique_end_timestamps:
            start_ts = end_ts - delta
            in_window = [
                (res, tx)
                for res, tx in verified_signals
                if start_ts <= ensure_utc(tx.transaction_timestamp) <= end_ts
            ]
            distinct_rules = sorted({res.rule_code for res, _ in in_window})
            if len(distinct_rules) >= 2:
                tx_ids = [tx.id for _, tx in in_window]
                unique_txs = {tx.id: tx for _, tx in in_window}.values()
                total_amount = sum(tx.amount for tx in unique_txs)
                max_amount = max(tx.amount for tx in unique_txs)

                return self.build_result(
                    customer_id=customer_id,
                    matched=True,
                    window_minutes=window_minutes,
                    matched_rule_codes=distinct_rules,
                    source_transaction_ids=tx_ids,
                    evidence={
                        "distinct_rule_count": len(distinct_rules),
                        "distinct_rule_codes": distinct_rules,
                        "transaction_count": len(set(tx_ids)),
                        "total_amount": str(total_amount),
                        "max_amount": str(max_amount),
                        "window_start": start_ts.isoformat(),
                        "window_end": end_ts.isoformat(),
                    },
                    explanation=(
                        f"Correlated {len(distinct_rules)} distinct transaction fraud signals "
                        f"({', '.join(distinct_rules)}) across {len(set(tx_ids))} transaction(s) "
                        f"within {window_minutes} minutes."
                    ),
                    correlation_timestamp=end_ts,
                )

        distinct_all = sorted({res.rule_code for res, _ in verified_signals})
        return self.build_result(
            customer_id=customer_id,
            matched=False,
            window_minutes=window_minutes,
            evidence={
                "distinct_rule_codes": distinct_all,
                "verified_transaction_count": len(tx_by_id),
            },
            explanation=(
                f"Fewer than 2 distinct TRANSACTION rule signals occurred within a "
                f"{window_minutes}-minute window."
            ),
        )
