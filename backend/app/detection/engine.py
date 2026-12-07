"""Unified detection service coordinating Transaction and ATO rule engines."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.detection.account_takeover.engine import AccountTakeoverDetectionEngine
from app.detection.base import InvalidRuleConfigError, RuleEvaluationResult
from app.detection.registry import get_registered_rule
from app.detection.transaction.engine import TransactionDetectionEngine
from app.models.customer import Customer
from app.models.fraud_rule import FraudRule
from app.models.login_event import LoginEvent
from app.models.transaction import Transaction


class ResourceNotFoundError(Exception):
    """Raised when a requested customer, transaction, login event, or rule is missing."""


class UnsupportedRuleTargetError(ValueError):
    """Raised when a rule is invoked with an incompatible target or category."""


class DetectionService:
    """Facade wrapping TransactionDetectionEngine and AccountTakeoverDetectionEngine."""

    def __init__(
        self,
        transaction_engine: TransactionDetectionEngine | None = None,
        ato_engine: AccountTakeoverDetectionEngine | None = None,
    ) -> None:
        self._tx_engine = transaction_engine or TransactionDetectionEngine()
        self._ato_engine = ato_engine or AccountTakeoverDetectionEngine()

    def _ensure_customer_exists(self, db: Session, customer_id: uuid.UUID) -> Customer:
        customer = db.get(Customer, customer_id)
        if customer is None:
            raise ResourceNotFoundError(f"Customer {customer_id} was not found.")
        return customer

    def _ensure_login_event_exists(
        self,
        db: Session,
        customer_id: uuid.UUID,
        login_event_id: uuid.UUID,
    ) -> LoginEvent:
        login_event = db.scalar(
            select(LoginEvent).where(
                LoginEvent.id == login_event_id,
                LoginEvent.customer_id == customer_id,
            )
        )
        if login_event is None:
            raise ResourceNotFoundError(
                f"LoginEvent {login_event_id} was not found for customer {customer_id}."
            )
        return login_event

    def _validate_rule_codes_for_category(
        self,
        rule_codes: Sequence[str] | None,
        expected_category: Literal["TRANSACTION", "ACCOUNT_TAKEOVER"],
    ) -> None:
        if rule_codes is None:
            return
        for code in rule_codes:
            rule = get_registered_rule(code)
            if rule is None:
                raise InvalidRuleConfigError(f"Unknown detection rule code: '{code}'.")
            if rule.rule_category != expected_category:
                raise UnsupportedRuleTargetError(
                    f"Rule '{code}' belongs to category '{rule.rule_category}' "
                    f"and cannot be evaluated in '{expected_category}' context."
                )

    def evaluate_transaction(
        self,
        db: Session,
        transaction_id: uuid.UUID,
        rule_codes: Sequence[str] | None = None,
    ) -> list[RuleEvaluationResult]:
        """Evaluate transaction detection rules against a single transaction."""
        tx = db.get(Transaction, transaction_id)
        if tx is None:
            raise ResourceNotFoundError(f"Transaction {transaction_id} was not found.")
        self._validate_rule_codes_for_category(rule_codes, "TRANSACTION")
        return self._tx_engine.evaluate_transaction(
            db,
            transaction_id=transaction_id,
            rule_codes=rule_codes,
        )

    def evaluate_customer_transactions(
        self,
        db: Session,
        customer_id: uuid.UUID,
        limit: int = 20,
        rule_codes: Sequence[str] | None = None,
    ) -> list[RuleEvaluationResult]:
        """Evaluate transaction detection rules across a customer's recent transactions."""
        self._ensure_customer_exists(db, customer_id)
        self._validate_rule_codes_for_category(rule_codes, "TRANSACTION")
        return self._tx_engine.evaluate_customer_transactions(
            db,
            customer_id=customer_id,
            limit=limit,
            rule_codes=rule_codes,
        )

    def evaluate_customer_security(
        self,
        db: Session,
        customer_id: uuid.UUID,
        login_event_id: uuid.UUID | None = None,
        rule_codes: Sequence[str] | None = None,
    ) -> list[RuleEvaluationResult]:
        """Evaluate Account Takeover detection rules for a customer."""
        self._ensure_customer_exists(db, customer_id)
        if login_event_id is not None:
            self._ensure_login_event_exists(db, customer_id, login_event_id)
        self._validate_rule_codes_for_category(rule_codes, "ACCOUNT_TAKEOVER")
        return self._ato_engine.evaluate_customer_security(
            db,
            customer_id=customer_id,
            login_event_id=login_event_id,
            rule_codes=rule_codes,
        )

    def evaluate_single_rule(
        self,
        db: Session,
        rule_code: str,
        customer_id: uuid.UUID,
        transaction_id: uuid.UUID | None = None,
        login_event_id: uuid.UUID | None = None,
    ) -> RuleEvaluationResult:
        """Evaluate a single registered detection rule for a customer/target."""
        rule = get_registered_rule(rule_code)
        if rule is None:
            raise ResourceNotFoundError(f"Detection rule '{rule_code}' was not found.")

        self._ensure_customer_exists(db, customer_id)

        if rule.rule_category == "TRANSACTION":
            if login_event_id is not None:
                raise UnsupportedRuleTargetError(
                    f"Rule '{rule_code}' is a TRANSACTION rule and does not accept login_event_id."
                )
            if transaction_id is not None:
                tx = db.scalar(
                    select(Transaction).where(
                        Transaction.id == transaction_id,
                        Transaction.customer_id == customer_id,
                    )
                )
                if tx is None:
                    raise ResourceNotFoundError(
                        f"Transaction {transaction_id} was not found for customer {customer_id}."
                    )
                return self._tx_engine.evaluate_transaction(
                    db,
                    transaction_id=transaction_id,
                    rule_codes=[rule_code],
                )[0]

            db_rule = db.scalar(select(FraudRule).where(FraudRule.rule_code == rule_code))
            raw_params = db_rule.parameters if db_rule is not None else None
            params = rule.resolve_parameters(raw_params)
            rule_name = db_rule.rule_name if db_rule is not None else rule.default_rule_name
            is_enabled = db_rule.is_enabled if db_rule is not None else True
            if not is_enabled:
                return rule.disabled_result(
                    customer_id=customer_id,
                    parameters=params,
                    rule_name=rule_name,
                )
            return rule.evaluate(
                db,
                customer_id=customer_id,
                parameters=params,
                rule_name=rule_name,
                transaction_id=None,
            )

        if transaction_id is not None:
            raise UnsupportedRuleTargetError(
                f"Rule '{rule_code}' is an ACCOUNT_TAKEOVER rule and does not accept transaction_id."
            )
        if login_event_id is not None:
            self._ensure_login_event_exists(db, customer_id, login_event_id)
        return self._ato_engine.evaluate_customer_security(
            db,
            customer_id=customer_id,
            login_event_id=login_event_id,
            rule_codes=[rule_code],
        )[0]
