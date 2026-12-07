"""Phase 4 Fraud Case Management core service."""

from __future__ import annotations

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cases import (
    CaseNotFoundError,
    CasePermissionError,
    CaseValidationError,
    DuplicateCaseForAlertError,
    InvalidCaseTransitionError,
    ensure_case_access,
)
from app.db.base import utc_now
from app.models.fraud_alert import FraudAlert
from app.models.fraud_case import (
    CaseActivity,
    CaseAlertLink,
    CaseAssignmentHistory,
    FraudCase,
)
from app.models.user import User, UserRole

VALID_PRIORITIES: frozenset[str] = frozenset({"LOW", "MEDIUM", "HIGH", "CRITICAL"})
VALID_STATUSES: frozenset[str] = frozenset(
    {"OPEN", "IN_PROGRESS", "PENDING_CUSTOMER", "ESCALATED", "RESOLVED", "CLOSED"}
)
RESOLVABLE_STATUSES: frozenset[str] = frozenset(
    {"IN_PROGRESS", "PENDING_CUSTOMER", "ESCALATED"}
)
VALID_RESOLUTION_OUTCOMES: frozenset[str] = frozenset(
    {
        "FRAUD_CONFIRMED",
        "FALSE_POSITIVE",
        "LEGITIMATE_ACTIVITY",
        "INSUFFICIENT_EVIDENCE",
        "ESCALATED",
        "CUSTOMER_UNREACHABLE",
    }
)


def _generate_case_reference() -> str:
    """Generate a unique human-readable case reference."""
    date_part = utc_now().strftime("%Y%m%d")
    short_hex = uuid.uuid4().hex[:8].upper()
    return f"CASE-{date_part}-{short_hex}"


def _validate_active_analyst(db: Session, analyst_id: uuid.UUID) -> User:
    """Verify that the target analyst user exists and is active."""
    user = db.get(User, analyst_id)
    if user is None:
        raise CaseNotFoundError(f"Analyst user {analyst_id} was not found.")
    if not user.is_active:
        raise CaseValidationError(f"Analyst user {analyst_id} is inactive.")
    return user


class CaseService:
    """Service managing fraud case creation, assignment, lifecycle transitions, and resolution."""

    ALLOWED_TRANSITIONS: dict[str, set[str]] = {
        "OPEN": {"IN_PROGRESS", "PENDING_CUSTOMER", "ESCALATED"},
        "IN_PROGRESS": {"PENDING_CUSTOMER", "ESCALATED", "RESOLVED"},
        "PENDING_CUSTOMER": {"IN_PROGRESS", "ESCALATED", "RESOLVED"},
        "ESCALATED": {"IN_PROGRESS", "RESOLVED"},
        "RESOLVED": {"CLOSED"},
        "CLOSED": set(),
    }

    def create_case_from_alert(
        self,
        db: Session,
        *,
        alert_id: uuid.UUID,
        actor: User,
        title: str | None = None,
        description: str | None = None,
        priority: str | None = None,
        assigned_analyst_id: uuid.UUID | None = None,
    ) -> FraudCase:
        """Create a new FraudCase from an existing FraudAlert, preventing duplicate links."""
        alert = db.get(FraudAlert, alert_id)
        if alert is None:
            raise CaseNotFoundError(f"FraudAlert {alert_id} was not found.")

        existing_link = db.scalar(
            select(CaseAlertLink).where(CaseAlertLink.alert_id == alert_id)
        )
        if existing_link is not None:
            raise DuplicateCaseForAlertError(
                f"FraudAlert {alert_id} is already linked to case {existing_link.case_id}."
            )

        resolved_priority = priority if priority is not None else alert.priority
        if resolved_priority not in VALID_PRIORITIES:
            raise CaseValidationError(f"Invalid case priority '{resolved_priority}'.")

        resolved_title = (title.strip() if title is not None else alert.title)[:200]
        if not resolved_title:
            raise CaseValidationError("Case title cannot be empty.")

        resolved_description = (
            description.strip() if description is not None else alert.description
        )
        if not resolved_description:
            raise CaseValidationError("Case description cannot be empty.")

        if assigned_analyst_id is not None:
            if actor.role != UserRole.ADMIN and assigned_analyst_id != actor.id:
                raise CasePermissionError(
                    "Analysts cannot assign a new case to another analyst."
                )
            _validate_active_analyst(db, assigned_analyst_id)

        try:
            with db.begin_nested():
                case = FraudCase(
                    case_reference=_generate_case_reference(),
                    customer_id=alert.customer_id,
                    primary_alert_id=alert.id,
                    assigned_analyst_id=assigned_analyst_id,
                    created_by=actor.id,
                    title=resolved_title,
                    description=resolved_description,
                    priority=resolved_priority,
                    status="OPEN",
                )
                db.add(case)
                db.flush()

                db.add(CaseAlertLink(case_id=case.id, alert_id=alert.id))
                db.add(
                    CaseActivity(
                        case_id=case.id,
                        actor_id=actor.id,
                        activity_type="CASE_CREATED",
                        description=f"Case {case.case_reference} created from alert {alert.id}.",
                        details={
                            "alert_id": str(alert.id),
                            "priority": resolved_priority,
                        },
                    )
                )

                if assigned_analyst_id is not None:
                    db.add(
                        CaseAssignmentHistory(
                            case_id=case.id,
                            previous_analyst_id=None,
                            assigned_analyst_id=assigned_analyst_id,
                            assigned_by=actor.id,
                            reason="Initial assignment on case creation",
                        )
                    )
                    db.add(
                        CaseActivity(
                            case_id=case.id,
                            actor_id=actor.id,
                            activity_type="ANALYST_ASSIGNED",
                            description=f"Case assigned to analyst {assigned_analyst_id}.",
                            details={
                                "previous_analyst_id": None,
                                "assigned_analyst_id": str(assigned_analyst_id),
                            },
                        )
                    )

                db.flush()
        except IntegrityError as exc:
            raise DuplicateCaseForAlertError(
                f"FraudAlert {alert_id} is already linked to an existing case."
            ) from exc

        return case

    def list_cases(
        self,
        db: Session,
        *,
        actor: User,
        status: str | None = None,
        priority: str | None = None,
        customer_id: uuid.UUID | None = None,
        assigned_analyst_id: uuid.UUID | None = None,
        search: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[FraudCase], int]:
        """List fraud cases with IDOR scoping, filtering, search, and deterministic pagination."""
        conditions = []
        if actor.role != UserRole.ADMIN:
            conditions.append(
                or_(
                    FraudCase.assigned_analyst_id.is_(None),
                    FraudCase.assigned_analyst_id == actor.id,
                )
            )

        if status is not None:
            conditions.append(FraudCase.status == status)
        if priority is not None:
            conditions.append(FraudCase.priority == priority)
        if customer_id is not None:
            conditions.append(FraudCase.customer_id == customer_id)
        if assigned_analyst_id is not None:
            conditions.append(FraudCase.assigned_analyst_id == assigned_analyst_id)

        if search:
            term = search.strip()
            if term:
                ref_match = FraudCase.case_reference.ilike(f"%{term}%")
                try:
                    parsed_uuid = uuid.UUID(term)
                except ValueError:
                    conditions.append(ref_match)
                else:
                    conditions.append(or_(ref_match, FraudCase.customer_id == parsed_uuid))

        count_stmt = select(func.count()).select_from(FraudCase)
        data_stmt = select(FraudCase)
        if conditions:
            count_stmt = count_stmt.where(*conditions)
            data_stmt = data_stmt.where(*conditions)

        total = db.scalar(count_stmt) or 0
        items = list(
            db.scalars(
                data_stmt.order_by(FraudCase.created_at.desc(), FraudCase.id.asc())
                .limit(limit)
                .offset(offset)
            ).all()
        )
        return items, total

    def get_case(
        self,
        db: Session,
        *,
        case_id: uuid.UUID,
        actor: User,
        for_update: bool = False,
    ) -> FraudCase:
        """Load a FraudCase by ID, enforce RBAC/IDOR access, and optionally lock for update."""
        if for_update:
            case = db.scalar(
                select(FraudCase).where(FraudCase.id == case_id).with_for_update()
            )
        else:
            case = db.get(FraudCase, case_id)

        if case is None:
            raise CaseNotFoundError(f"FraudCase {case_id} was not found.")

        ensure_case_access(case, actor)
        return case

    def update_case(
        self,
        db: Session,
        *,
        case_id: uuid.UUID,
        actor: User,
        title: str | None = None,
        description: str | None = None,
        priority: str | None = None,
    ) -> FraudCase:
        """Update editable fields of an open/active case and log timeline activity."""
        case = self.get_case(db, case_id=case_id, actor=actor, for_update=True)
        if case.status == "CLOSED":
            raise InvalidCaseTransitionError("Closed cases cannot be modified.")

        updated_fields: list[str] = []

        if title is not None:
            cleaned_title = title.strip()[:200]
            if not cleaned_title:
                raise CaseValidationError("Case title cannot be empty.")
            if cleaned_title != case.title:
                case.title = cleaned_title
                updated_fields.append("title")

        if description is not None:
            cleaned_description = description.strip()
            if not cleaned_description:
                raise CaseValidationError("Case description cannot be empty.")
            if cleaned_description != case.description:
                case.description = cleaned_description
                updated_fields.append("description")

        if priority is not None:
            if priority not in VALID_PRIORITIES:
                raise CaseValidationError(f"Invalid case priority '{priority}'.")
            if priority != case.priority:
                old_priority = case.priority
                case.priority = priority
                db.add(
                    CaseActivity(
                        case_id=case.id,
                        actor_id=actor.id,
                        activity_type="PRIORITY_CHANGED",
                        description=f"Case priority changed from {old_priority} to {priority}.",
                        details={
                            "previous_priority": old_priority,
                            "new_priority": priority,
                        },
                    )
                )

        if updated_fields:
            db.add(
                CaseActivity(
                    case_id=case.id,
                    actor_id=actor.id,
                    activity_type="CASE_UPDATED",
                    description=f"Updated case fields: {', '.join(updated_fields)}.",
                    details={"updated_fields": updated_fields},
                )
            )

        db.flush()
        return case

    def assign_case(
        self,
        db: Session,
        *,
        case_id: uuid.UUID,
        actor: User,
        assigned_analyst_id: uuid.UUID,
        reason: str | None = None,
    ) -> FraudCase:
        """Assign or reassign a FraudCase to an active analyst with audit history."""
        case = self.get_case(db, case_id=case_id, actor=actor, for_update=True)
        if case.status == "CLOSED":
            raise InvalidCaseTransitionError("Closed cases cannot be reassigned.")

        if actor.role != UserRole.ADMIN:
            if case.assigned_analyst_id is not None:
                raise CasePermissionError(
                    "Only administrators can reassign an already-assigned case."
                )
            if assigned_analyst_id != actor.id:
                raise CasePermissionError(
                    "Analysts can only claim unassigned cases for themselves."
                )

        _validate_active_analyst(db, assigned_analyst_id)

        previous_analyst_id = case.assigned_analyst_id
        case.assigned_analyst_id = assigned_analyst_id

        activity_type = (
            "ANALYST_REASSIGNED" if previous_analyst_id is not None else "ANALYST_ASSIGNED"
        )
        db.add(
            CaseAssignmentHistory(
                case_id=case.id,
                previous_analyst_id=previous_analyst_id,
                assigned_analyst_id=assigned_analyst_id,
                assigned_by=actor.id,
                reason=reason,
            )
        )
        db.add(
            CaseActivity(
                case_id=case.id,
                actor_id=actor.id,
                activity_type=activity_type,
                description=(
                    f"Case reassigned to analyst {assigned_analyst_id}."
                    if previous_analyst_id is not None
                    else f"Case assigned to analyst {assigned_analyst_id}."
                ),
                details={
                    "previous_analyst_id": (
                        str(previous_analyst_id) if previous_analyst_id is not None else None
                    ),
                    "assigned_analyst_id": str(assigned_analyst_id),
                    "reason": reason,
                },
            )
        )
        db.flush()
        return case

    def transition_status(
        self,
        db: Session,
        *,
        case_id: uuid.UUID,
        actor: User,
        new_status: str,
        reason: str | None = None,
    ) -> FraudCase:
        """Transition a FraudCase status along ALLOWED_TRANSITIONS."""
        case = self.get_case(db, case_id=case_id, actor=actor, for_update=True)
        if new_status not in VALID_STATUSES:
            raise InvalidCaseTransitionError(f"Unknown case status '{new_status}'.")

        allowed = self.ALLOWED_TRANSITIONS.get(case.status, set())
        if new_status not in allowed:
            raise InvalidCaseTransitionError(
                f"Cannot transition case from '{case.status}' to '{new_status}'."
            )

        if new_status in {"RESOLVED", "CLOSED"} and not case.resolution_outcome:
            raise InvalidCaseTransitionError(
                "Case cannot be transitioned to RESOLVED or CLOSED without a resolution outcome."
            )

        old_status = case.status
        case.status = new_status
        if new_status == "CLOSED" and case.closed_at is None:
            case.closed_at = utc_now()

        db.add(
            CaseActivity(
                case_id=case.id,
                actor_id=actor.id,
                activity_type="STATUS_CHANGED",
                description=f"Case status changed from {old_status} to {new_status}.",
                details={
                    "previous_status": old_status,
                    "new_status": new_status,
                    "reason": reason,
                },
            )
        )
        db.flush()
        return case

    def resolve_case(
        self,
        db: Session,
        *,
        case_id: uuid.UUID,
        actor: User,
        resolution_outcome: str,
        resolution_explanation: str,
        close_immediately: bool = False,
    ) -> FraudCase:
        """Resolve (and optionally close) a FraudCase with structured outcome & explanation."""
        case = self.get_case(db, case_id=case_id, actor=actor, for_update=True)
        if case.status not in RESOLVABLE_STATUSES:
            raise InvalidCaseTransitionError(
                f"Cannot resolve case in status '{case.status}'; "
                f"expected one of {sorted(RESOLVABLE_STATUSES)}."
            )

        if resolution_outcome not in VALID_RESOLUTION_OUTCOMES:
            raise CaseValidationError(
                f"Invalid resolution outcome '{resolution_outcome}'."
            )

        cleaned_explanation = resolution_explanation.strip() if resolution_explanation else ""
        if not cleaned_explanation:
            raise CaseValidationError(
                "Resolution explanation is required and cannot be empty."
            )

        now = utc_now()
        old_status = case.status
        case.resolution_outcome = resolution_outcome
        case.resolution_explanation = cleaned_explanation
        case.resolved_by = actor.id
        case.resolved_at = now
        case.status = "CLOSED" if close_immediately else "RESOLVED"
        if close_immediately:
            case.closed_at = now

        db.add(
            CaseActivity(
                case_id=case.id,
                actor_id=actor.id,
                activity_type="CASE_RESOLVED",
                description=f"Case resolved with outcome {resolution_outcome}.",
                details={
                    "previous_status": old_status,
                    "resolution_outcome": resolution_outcome,
                    "resolution_explanation": cleaned_explanation,
                },
            )
        )
        if close_immediately:
            db.add(
                CaseActivity(
                    case_id=case.id,
                    actor_id=actor.id,
                    activity_type="CASE_CLOSED",
                    description=f"Case {case.case_reference} closed immediately upon resolution.",
                    details={"resolution_outcome": resolution_outcome},
                )
            )

        db.flush()
        return case
