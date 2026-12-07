"""TXN_NEW_BENEFICIARY: Flags transfers to a recently added beneficiary."""

from __future__ import annotations

import uuid
from typing import Any, ClassVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.detection.base import RuleEvaluationResult
from app.detection.transaction.rules.base import BaseTransactionRule
from app.models.beneficiary import Beneficiary


class NewBeneficiaryRule(BaseTransactionRule):
    """Compare beneficiary creation timestamp against transaction timestamp."""

    rule_code: ClassVar[str] = "TXN_NEW_BENEFICIARY"
    default_rule_name: ClassVar[str] = "Transfer to Newly Added Beneficiary"
    default_parameters: ClassVar[dict[str, Any]] = {
        "new_beneficiary_hours": 24,
        "min_amount": 500.0,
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

        new_beneficiary_hours = float(parameters["new_beneficiary_hours"])
        min_amount = float(parameters["min_amount"])
        tx_amount = float(tx.amount)

        if tx.beneficiary_id is None:
            return self._build_result(
                matched=False,
                customer_id=customer_id,
                parameters=parameters,
                rule_name=rule_name,
                transaction=tx,
                explanation="Transaction has no associated beneficiary.",
                evidence={"has_beneficiary": False},
            )

        beneficiary = db.scalar(
            select(Beneficiary).where(Beneficiary.id == tx.beneficiary_id)
        )
        if beneficiary is None:
            return self._build_result(
                matched=False,
                customer_id=customer_id,
                parameters=parameters,
                rule_name=rule_name,
                transaction=tx,
                explanation="Referenced beneficiary record could not be found.",
                evidence={
                    "has_beneficiary": True,
                    "beneficiary_id": str(tx.beneficiary_id),
                    "beneficiary_found": False,
                },
            )

        age_seconds = (tx.transaction_timestamp - beneficiary.created_at).total_seconds()
        age_hours = age_seconds / 3600.0

        matched = (
            tx_amount >= min_amount
            and age_hours <= new_beneficiary_hours
        )

        explanation = (
            f"Transfer of {tx_amount:.2f} {tx.currency} sent to beneficiary "
            f"'{beneficiary.beneficiary_name}' created {age_hours:.2f} hours earlier "
            f"(threshold <= {new_beneficiary_hours:.2f}h, min amount >= {min_amount:.2f})."
            if matched
            else f"Transfer to beneficiary '{beneficiary.beneficiary_name}' did not meet "
            f"new-beneficiary criteria (age={age_hours:.2f}h, amount={tx_amount:.2f})."
        )

        return self._build_result(
            matched=matched,
            customer_id=customer_id,
            parameters=parameters,
            rule_name=rule_name,
            transaction=tx,
            explanation=explanation,
            evidence={
                "has_beneficiary": True,
                "beneficiary_id": str(beneficiary.id),
                "beneficiary_reference": beneficiary.beneficiary_reference,
                "beneficiary_created_at": beneficiary.created_at.isoformat(),
                "transaction_timestamp": tx.transaction_timestamp.isoformat(),
                "beneficiary_age_hours": round(age_hours, 2),
                "new_beneficiary_hours": new_beneficiary_hours,
                "transaction_amount": round(tx_amount, 2),
                "min_amount": min_amount,
            },
        )
