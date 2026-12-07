"""Event Correlation Engine orchestrating multi-event fraud pattern evaluation."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.correlation.base import BaseCorrelationPattern, CorrelationPatternResult
from app.correlation.registry import list_correlation_patterns
from app.detection.base import RuleEvaluationResult
from app.models.correlation_result import CorrelationResult


class EventCorrelationEngine:
    """Evaluates registered correlation patterns for a customer and persists unique matches."""

    def __init__(
        self,
        patterns: Sequence[BaseCorrelationPattern] | None = None,
    ) -> None:
        self._patterns: tuple[BaseCorrelationPattern, ...] = (
            tuple(patterns) if patterns is not None else tuple(list_correlation_patterns())
        )

    def evaluate_customer(
        self,
        db: Session,
        customer_id: uuid.UUID,
        detection_results: Sequence[RuleEvaluationResult],
        window_minutes: int | None = None,
        persist: bool = True,
    ) -> list[CorrelationPatternResult]:
        """Run all correlation patterns for customer_id and optionally persist matched rows."""
        if window_minutes is not None and window_minutes <= 0:
            raise ValueError(f"window_minutes must be > 0, got {window_minutes}")

        results: list[CorrelationPatternResult] = []
        for pattern in self._patterns:
            effective_window = (
                window_minutes if window_minutes is not None else pattern.default_window_minutes
            )
            result = pattern.evaluate(
                db,
                customer_id=customer_id,
                detection_results=detection_results,
                window_minutes=effective_window,
            )
            results.append(result)

            if persist and result.matched:
                self._persist_if_new(db, result)

        return results

    def _persist_if_new(self, db: Session, result: CorrelationPatternResult) -> None:
        """Insert CorrelationResult only if correlation_fingerprint does not already exist."""
        existing_id = db.scalar(
            select(CorrelationResult.id).where(
                CorrelationResult.correlation_fingerprint == result.correlation_fingerprint
            )
        )
        if existing_id is not None:
            return

        row = CorrelationResult(
            customer_id=result.customer_id,
            pattern_code=result.pattern_code,
            pattern_name=result.pattern_name,
            correlation_fingerprint=result.correlation_fingerprint,
            window_minutes=result.window_minutes,
            matched_rule_codes=list(result.matched_rule_codes),
            source_transaction_ids=[str(uid) for uid in result.source_transaction_ids],
            source_login_event_ids=[str(uid) for uid in result.source_login_event_ids],
            source_security_event_ids=[str(uid) for uid in result.source_security_event_ids],
            source_beneficiary_ids=[str(uid) for uid in result.source_beneficiary_ids],
            evidence=dict(result.evidence),
            explanation=result.explanation,
            correlation_timestamp=result.correlation_timestamp,
        )
        try:
            with db.begin_nested():
                db.add(row)
                db.flush()
        except IntegrityError:
            # Concurrent evaluation already persisted this correlation_fingerprint
            pass
