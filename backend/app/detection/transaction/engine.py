"""Deterministic Transaction Fraud Detection Engine."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.detection.base import RuleEvaluationResult
from app.detection.transaction.rules import ALL_TRANSACTION_RULES
from app.detection.transaction.rules.base import BaseTransactionRule
from app.models.fraud_rule import FraudRule
from app.models.transaction import Transaction


class TransactionDetectionEngine:
    """Evaluates deterministic transaction fraud rules against DB transactions."""

    def __init__(self, rules: Sequence[BaseTransactionRule] | None = None) -> None:
        rule_list = tuple(rules) if rules is not None else ALL_TRANSACTION_RULES
        self._rules_by_code: dict[str, BaseTransactionRule] = {
            rule.rule_code: rule for rule in rule_list
        }

    @property
    def rules(self) -> tuple[BaseTransactionRule, ...]:
        """Return registered transaction rules in evaluation order."""
        return tuple(self._rules_by_code.values())

    def _select_rules(
        self, rule_codes: Sequence[str] | None
    ) -> list[BaseTransactionRule]:
        if rule_codes is None:
            return list(self._rules_by_code.values())

        unknown = [code for code in rule_codes if code not in self._rules_by_code]
        if unknown:
            raise ValueError(
                f"Unknown transaction rule code(s): {', '.join(sorted(unknown))}"
            )
        return [self._rules_by_code[code] for code in rule_codes]

    def _load_db_rules(
        self, db: Session, rule_codes: Sequence[str]
    ) -> dict[str, FraudRule]:
        if not rule_codes:
            return {}
        rows = db.scalars(
            select(FraudRule).where(FraudRule.rule_code.in_(list(rule_codes)))
        ).all()
        return {row.rule_code: row for row in rows}

    def _evaluate_tx_with_rules(
        self,
        db: Session,
        tx: Transaction,
        selected_rules: Sequence[BaseTransactionRule],
        db_rules: dict[str, FraudRule],
    ) -> list[RuleEvaluationResult]:
        results: list[RuleEvaluationResult] = []
        for rule in selected_rules:
            db_rule = db_rules.get(rule.rule_code)
            raw_params = db_rule.parameters if db_rule is not None else None
            resolved_params = rule.resolve_parameters(raw_params)
            rule_name = db_rule.rule_name if db_rule is not None else rule.default_rule_name
            is_enabled = db_rule.is_enabled if db_rule is not None else True

            if not is_enabled:
                results.append(
                    rule.disabled_result(
                        customer_id=tx.customer_id,
                        parameters=resolved_params,
                        rule_name=rule_name,
                        related_transaction_id=tx.id,
                        detection_timestamp=tx.transaction_timestamp,
                    )
                )
                continue

            results.append(
                rule.evaluate(
                    db,
                    customer_id=tx.customer_id,
                    parameters=resolved_params,
                    rule_name=rule_name,
                    transaction_id=tx.id,
                )
            )
        return results

    def evaluate_transaction(
        self,
        db: Session,
        transaction_id: uuid.UUID,
        rule_codes: Sequence[str] | None = None,
    ) -> list[RuleEvaluationResult]:
        """Evaluate enabled transaction rules against a single transaction."""
        tx = db.scalar(select(Transaction).where(Transaction.id == transaction_id))
        if tx is None:
            raise ValueError(f"Transaction {transaction_id} was not found.")

        selected_rules = self._select_rules(rule_codes)
        db_rules = self._load_db_rules(db, [r.rule_code for r in selected_rules])
        return self._evaluate_tx_with_rules(db, tx, selected_rules, db_rules)

    def evaluate_customer_transactions(
        self,
        db: Session,
        customer_id: uuid.UUID,
        limit: int = 20,
        rule_codes: Sequence[str] | None = None,
    ) -> list[RuleEvaluationResult]:
        """Evaluate transaction rules across a customer's most recent transactions."""
        if limit <= 0:
            raise ValueError(f"limit must be > 0, got {limit}")

        transactions = db.scalars(
            select(Transaction)
            .where(Transaction.customer_id == customer_id)
            .order_by(Transaction.transaction_timestamp.desc())
            .limit(limit)
        ).all()

        selected_rules = self._select_rules(rule_codes)
        db_rules = self._load_db_rules(db, [r.rule_code for r in selected_rules])

        results: list[RuleEvaluationResult] = []
        for tx in transactions:
            results.extend(self._evaluate_tx_with_rules(db, tx, selected_rules, db_rules))
        return results
