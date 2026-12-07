"""Phase 4 Case Management, Investigation, and Customer Verification Simulation package."""

from app.models.fraud_case import FraudCase
from app.models.user import User, UserRole


class CaseNotFoundError(Exception):
    """Raised when a FraudCase or related alert/analyst cannot be found."""


class DuplicateCaseForAlertError(Exception):
    """Raised when a FraudAlert is already linked to an existing FraudCase."""


class InvalidCaseTransitionError(ValueError):
    """Raised when a case status transition or resolution violates the lifecycle."""


class CasePermissionError(PermissionError):
    """Raised when an analyst attempts an unauthorized action on another analyst's case."""


class CaseValidationError(ValueError):
    """Raised when case, note, evidence, or verification input fails business validation."""


class VerificationNotFoundError(Exception):
    """Raised when a CustomerVerification record cannot be found for a case."""


class InvalidVerificationStateError(ValueError):
    """Raised when a CustomerVerification is already completed or in an invalid state."""


def ensure_case_access(case: FraudCase, actor: User) -> None:
    """Enforce case-level IDOR protection: ADMIN sees all; ANALYST sees unassigned or own cases."""
    if actor.role == UserRole.ADMIN:
        return
    if case.assigned_analyst_id is not None and case.assigned_analyst_id != actor.id:
        raise CasePermissionError(
            "Analysts cannot access or modify cases assigned to another analyst."
        )
