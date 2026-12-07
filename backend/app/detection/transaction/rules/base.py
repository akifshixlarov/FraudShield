"""Shared base class and helpers for deterministic transaction fraud rules."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, ClassVar, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.detection.base import BaseDetectionRule, RuleEvaluationResult
from app.models.transaction import Transaction


class BaseTransactionRule(BaseDetectionRule):
    """Base class for all TRANSACTION category detection rules."""

    rule_category: ClassVar[Literal["TRANSACTION", "ACCOUNT_TAKEOVER"]] = "TRANSACTION"

    def _load_target_transaction(
        self,
        db: Session,
        *,
        customer_id: uuid.UUID,
        transaction_id: uuid.UUID | None,
    ) -> Transaction | None:
        """Load the specified transaction for customer, or latest if omitted."""
        stmt = select(Transaction).where(Transaction.customer_id == customer_id)
        if transaction_id is not None:
            stmt = stmt.where(Transaction.id == transaction_id)
        else:
            stmt = stmt.order_by(Transaction.transaction_timestamp.desc()).limit(1)
        return db.scalar(stmt)

    def _build_result(
        self,
        *,
        matched: bool,
        customer_id: uuid.UUID,
        parameters: dict[str, Any],
        explanation: str,
        evidence: dict[str, Any],
        rule_name: str | None = None,
        transaction: Transaction | None = None,
        detection_timestamp: datetime | None = None,
    ) -> RuleEvaluationResult:
        """Construct a standardized RuleEvaluationResult for transaction rules."""
        ts = detection_timestamp or (
            transaction.transaction_timestamp if transaction is not None else None
        )
        if ts is None:
            from app.detection.base import utc_now

            ts = utc_now()

        return RuleEvaluationResult(
            rule_code=self.rule_code,
            rule_name=rule_name or self.default_rule_name,
            rule_category=self.rule_category,
            matched=matched,
            customer_id=customer_id,
            related_transaction_id=transaction.id if transaction is not None else None,
            related_login_event_id=None,
            detection_timestamp=ts,
            evidence=evidence,
            explanation=explanation,
            evaluated_parameters=parameters,
        )

    def _missing_transaction_result(
        self,
        *,
        customer_id: uuid.UUID,
        parameters: dict[str, Any],
        rule_name: str | None = None,
        transaction_id: uuid.UUID | None = None,
    ) -> RuleEvaluationResult:
        """Return a non-matching result when the target transaction cannot be found."""
        return self._build_result(
            matched=False,
            customer_id=customer_id,
            parameters=parameters,
            rule_name=rule_name,
            explanation="Target transaction was not found for this customer.",
            evidence={
                "transaction_found": False,
                "requested_transaction_id": str(transaction_id) if transaction_id else None,
            },
        )
