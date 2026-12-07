"""Simulation-only customer verification service for FraudShield Phase 4 cases."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cases import (
    CaseNotFoundError,
    CaseValidationError,
    InvalidCaseTransitionError,
    InvalidVerificationStateError,
    VerificationNotFoundError,
    ensure_case_access,
)
from app.db.base import utc_now
from app.models.fraud_case import CaseActivity, CustomerVerification, FraudCase
from app.models.user import User

VALID_VERIFICATION_METHODS = frozenset(
    {
        "SIMULATED_PHONE_CALL",
        "SIMULATED_EMAIL",
        "SIMULATED_IN_APP_CONFIRMATION",
    }
)

VALID_COMPLETION_OUTCOMES = frozenset(
    {
        "CONFIRMED_LEGITIMATE",
        "CONFIRMED_FRAUD",
        "CUSTOMER_UNREACHABLE",
        "INCONCLUSIVE",
    }
)

_AUTO_CASE_TRANSITION_ELIGIBLE_STATUSES = frozenset(
    {"OPEN", "IN_PROGRESS", "PENDING_CUSTOMER"}
)


class VerificationService:
    """Manages simulation-only customer verification workflows for fraud cases."""

    def _get_case(
        self,
        db: Session,
        case_id: uuid.UUID,
        *,
        for_update: bool = False,
    ) -> FraudCase:
        """Load a FraudCase by ID or raise CaseNotFoundError."""
        stmt = select(FraudCase).where(FraudCase.id == case_id)
        if for_update:
            stmt = stmt.with_for_update()
        case = db.scalar(stmt)
        if case is None:
            raise CaseNotFoundError(f"FraudCase {case_id} was not found.")
        return case

    def initiate_verification(
        self,
        db: Session,
        *,
        case_id: uuid.UUID,
        actor: User,
        verification_method: str,
        analyst_notes: str | None = None,
    ) -> CustomerVerification:
        """Initiate a simulated customer verification attempt for a fraud case."""
        case = self._get_case(db, case_id)
        ensure_case_access(case, actor)

        if case.status == "CLOSED":
            raise InvalidCaseTransitionError(
                "Cannot initiate customer verification on a CLOSED case."
            )

        if verification_method not in VALID_VERIFICATION_METHODS:
            raise CaseValidationError(
                f"Invalid verification_method '{verification_method}'. "
                f"Expected one of: {', '.join(sorted(VALID_VERIFICATION_METHODS))}."
            )

        verification = CustomerVerification(
            case_id=case.id,
            customer_id=case.customer_id,
            initiated_by=actor.id,
            verification_method=verification_method,
            verification_status="PENDING",
            outcome="PENDING",
            analyst_notes=analyst_notes,
            initiated_at=utc_now(),
        )
        db.add(verification)
        db.flush()

        activity = CaseActivity(
            case_id=case.id,
            actor_id=actor.id,
            activity_type="VERIFICATION_INITIATED",
            description=(
                f"Initiated simulated customer verification via {verification_method}."
            ),
            details={
                "verification_id": str(verification.id),
                "method": verification_method,
                "simulated": True,
            },
        )
        db.add(activity)
        db.flush()
        return verification

    def list_verifications(
        self,
        db: Session,
        *,
        case_id: uuid.UUID,
        actor: User,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[CustomerVerification], int]:
        """List simulated customer verifications for a case ordered chronologically."""
        case = self._get_case(db, case_id)
        ensure_case_access(case, actor)

        total = int(
            db.scalar(
                select(func.count())
                .select_from(CustomerVerification)
                .where(CustomerVerification.case_id == case_id)
            )
            or 0
        )
        data_stmt = (
            select(CustomerVerification)
            .where(CustomerVerification.case_id == case_id)
            .order_by(
                CustomerVerification.initiated_at.asc(),
                CustomerVerification.id.asc(),
            )
            .offset(offset)
            .limit(limit)
        )
        items = list(db.scalars(data_stmt).all())
        return items, total

    def complete_verification(
        self,
        db: Session,
        *,
        case_id: uuid.UUID,
        verification_id: uuid.UUID,
        actor: User,
        outcome: str,
        analyst_notes: str | None = None,
        update_case_status: bool = False,
    ) -> CustomerVerification:
        """Complete a pending simulated customer verification and optionally update case status."""
        case = self._get_case(db, case_id, for_update=True)
        ensure_case_access(case, actor)
        if case.status == "CLOSED":
            raise InvalidCaseTransitionError(
                "Cannot complete customer verification on a CLOSED case."
            )

        verification = db.scalar(
            select(CustomerVerification)
            .where(
                CustomerVerification.id == verification_id,
                CustomerVerification.case_id == case_id,
            )
            .with_for_update()
        )
        if verification is None:
            raise VerificationNotFoundError(
                f"CustomerVerification {verification_id} was not found for case {case_id}."
            )

        if verification.verification_status == "COMPLETED":
            raise InvalidVerificationStateError(
                f"CustomerVerification {verification_id} is already COMPLETED."
            )

        if outcome not in VALID_COMPLETION_OUTCOMES:
            raise CaseValidationError(
                f"Invalid verification outcome '{outcome}'. "
                f"Expected one of: {', '.join(sorted(VALID_COMPLETION_OUTCOMES))}."
            )

        verification.verification_status = "COMPLETED"
        verification.outcome = outcome
        verification.completed_at = utc_now()
        if analyst_notes is not None:
            verification.analyst_notes = analyst_notes

        completion_activity = CaseActivity(
            case_id=case.id,
            actor_id=actor.id,
            activity_type="VERIFICATION_COMPLETED",
            description=(
                f"Completed simulated customer verification ({verification.verification_method}) "
                f"with outcome {outcome}."
            ),
            details={
                "verification_id": str(verification.id),
                "method": verification.verification_method,
                "outcome": outcome,
                "simulated": True,
            },
        )
        db.add(completion_activity)

        if update_case_status and case.status in _AUTO_CASE_TRANSITION_ELIGIBLE_STATUSES:
            new_status: str | None = None
            if outcome == "CUSTOMER_UNREACHABLE" and case.status != "PENDING_CUSTOMER":
                new_status = "PENDING_CUSTOMER"
            elif (
                outcome in {"CONFIRMED_LEGITIMATE", "CONFIRMED_FRAUD"}
                and case.status == "PENDING_CUSTOMER"
            ):
                new_status = "IN_PROGRESS"

            if new_status is not None:
                previous_status = case.status
                case.status = new_status
                db.add(
                    CaseActivity(
                        case_id=case.id,
                        actor_id=actor.id,
                        activity_type="STATUS_CHANGED",
                        description=(
                            f"Case status transitioned from {previous_status} to {new_status} "
                            f"based on verification outcome {outcome}."
                        ),
                        details={
                            "previous_status": previous_status,
                            "new_status": new_status,
                            "verification_id": str(verification.id),
                            "outcome": outcome,
                        },
                    )
                )

        db.flush()
        return verification
