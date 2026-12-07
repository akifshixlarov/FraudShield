"""TXN_UNUSUAL_MERCHANT_ACTIVITY: Flags high-risk merchant categories unseen in history."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any, ClassVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.detection.base import InvalidRuleConfigError, RuleEvaluationResult
from app.detection.transaction.rules.base import BaseTransactionRule
from app.models.transaction import Transaction


class UnusualMerchantActivityRule(BaseTransactionRule):
    """Detect high-value transactions in high-risk merchant categories unseen in history."""

    rule_code: ClassVar[str] = "TXN_UNUSUAL_MERCHANT_ACTIVITY"
    default_rule_name: ClassVar[str] = "Unusual High-Risk Merchant Activity"
    default_parameters: ClassVar[dict[str, Any]] = {
        "lookback_days": 30,
        "high_risk_categories": ["WIRE_TRANSFER", "ELECTRONICS", "CRYPTO", "GAMBLING"],
        "min_amount": 1000.0,
    }

    def _validate_parameters(self, params: dict[str, Any]) -> None:
        super()._validate_parameters(params)
        categories = params.get("high_risk_categories")
        if not isinstance(categories, list) or not all(
            isinstance(c, str) and c.strip() for c in categories
        ):
            raise InvalidRuleConfigError(
                f"Parameter 'high_risk_categories' for {self.rule_code} must be a list of strings."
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
        high_risk_categories = {
            str(c).upper() for c in parameters["high_risk_categories"]
        }
        min_amount = float(parameters["min_amount"])
        tx_amount = float(tx.amount)
        tx_category = tx.merchant_category.upper()
        lookback_start = tx.transaction_timestamp - timedelta(days=lookback_days)

        prior_categories_raw = db.scalars(
            select(Transaction.merchant_category).where(
                Transaction.customer_id == customer_id,
                Transaction.id != tx.id,
                Transaction.transaction_timestamp < tx.transaction_timestamp,
                Transaction.transaction_timestamp >= lookback_start,
            )
        ).all()

        prior_count = len(prior_categories_raw)
        seen_categories = {str(c).upper() for c in prior_categories_raw}
        is_high_risk_category = tx_category in high_risk_categories
        is_unseen_category = tx_category not in seen_categories

        matched = (
            prior_count >= 1
            and tx_amount >= min_amount
            and is_high_risk_category
            and is_unseen_category
        )

        if matched:
            explanation = (
                f"High-value transaction ({tx_amount:.2f} {tx.currency} >= {min_amount:.2f}) "
                f"in high-risk category '{tx_category}' never seen in customer's "
                f"{lookback_days}-day history ({prior_count} prior transactions)."
            )
        elif prior_count == 0:
            explanation = (
                f"Insufficient prior history in {lookback_days}-day lookback window "
                f"to establish merchant category baseline."
            )
        else:
            explanation = (
                f"Merchant category '{tx_category}' with amount {tx_amount:.2f} {tx.currency} "
                f"did not trigger unusual high-risk merchant activity."
            )

        return self._build_result(
            matched=matched,
            customer_id=customer_id,
            parameters=parameters,
            rule_name=rule_name,
            transaction=tx,
            explanation=explanation,
            evidence={
                "merchant_category": tx_category,
                "merchant_name": tx.merchant_name,
                "transaction_amount": round(tx_amount, 2),
                "min_amount": min_amount,
                "is_high_risk_category": is_high_risk_category,
                "is_unseen_category": is_unseen_category,
                "prior_transaction_count": prior_count,
                "prior_categories": sorted(seen_categories),
                "lookback_days": lookback_days,
            },
        )
