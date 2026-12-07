"""Investigation workflow service for append-only notes, evidence linking, and case timelines."""

from __future__ import annotations

import uuid
from typing import Any, TypeVar

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cases import (
    CaseNotFoundError,
    CaseValidationError,
    InvalidCaseTransitionError,
    ensure_case_access,
)
from app.models.correlation_result import CorrelationResult
from app.models.fraud_alert import FraudAlert
from app.models.fraud_case import (
    CaseActivity,
    CaseEvidence,
    FraudCase,
    InvestigationNote,
)
from app.models.login_event import LoginEvent
from app.models.security_event import CustomerSecurityEvent
from app.models.transaction import Transaction
from app.models.user import User

T = TypeVar("T", InvestigationNote, CaseEvidence, CaseActivity)

ALLOWED_NOTE_CATEGORIES: frozenset[str] = frozenset(
    {
        "INITIAL_REVIEW",
        "TRANSACTION_REVIEW",
        "ACCOUNT_SECURITY_REVIEW",
        "CUSTOMER_CONTACT",
        "EVIDENCE_REVIEW",
        "ESCALATION",
        "FINAL_DECISION",
    }
)

ALLOWED_EVIDENCE_TYPES: frozenset[str] = frozenset(
    {
        "TRANSACTION",
        "LOGIN_EVENT",
        "DETECTION_RESULT",
        "CORRELATION_RESULT",
        "ALERT",
        "SECURITY_EVENT",
    }
)

_EVIDENCE_MODEL_MAP: dict[str, type[Any]] = {
    "TRANSACTION": Transaction,
    "LOGIN_EVENT": LoginEvent,
    "CORRELATION_RESULT": CorrelationResult,
    "ALERT": FraudAlert,
    "SECURITY_EVENT": CustomerSecurityEvent,
}


class InvestigationService:
    """Service for append-only investigation notes, evidence references, and case timelines."""

    def _get_case_with_access(
        self,
        db: Session,
        case_id: uuid.UUID,
        actor: User,
    ) -> FraudCase:
        """Load a FraudCase and enforce actor-level IDOR access control."""
        case = db.get(FraudCase, case_id)
        if case is None:
            raise CaseNotFoundError(f"Fraud case '{case_id}' not found.")
        ensure_case_access(case, actor)
        return case

    def _list_case_records(
        self,
        db: Session,
        model: type[T],
        case_id: uuid.UUID,
        limit: int,
        offset: int,
    ) -> tuple[list[T], int]:
        """Return paginated case child records ordered chronologically."""
        if limit < 1 or offset < 0:
            raise CaseValidationError("Pagination requires limit >= 1 and offset >= 0.")

        count_stmt = select(func.count()).select_from(model).where(model.case_id == case_id)
        data_stmt = (
            select(model)
            .where(model.case_id == case_id)
            .order_by(model.created_at.asc(), model.id.asc())
            .limit(limit)
            .offset(offset)
        )
        total = db.scalar(count_stmt) or 0
        items = list(db.scalars(data_stmt).all())
        return items, total

    def _validate_evidence_reference(
        self,
        db: Session,
        *,
        case: FraudCase,
        evidence_type: str,
        reference_id: str,
    ) -> str:
        """Validate evidence_type and verify referenced entity exists and belongs to the case customer."""
        if evidence_type not in ALLOWED_EVIDENCE_TYPES:
            raise CaseValidationError(
                f"Invalid evidence_type '{evidence_type}'. "
                f"Allowed values: {sorted(ALLOWED_EVIDENCE_TYPES)}."
            )

        clean_ref = reference_id.strip() if isinstance(reference_id, str) else ""
        if not clean_ref:
            raise CaseValidationError("Evidence reference_id must be a non-empty string.")
        if len(clean_ref) > 64:
            raise CaseValidationError("Evidence reference_id must not exceed 64 characters.")

        model = _EVIDENCE_MODEL_MAP.get(evidence_type)
        if model is None:
            # DETECTION_RESULT uses an external/rule evaluation identifier rather than a dedicated ORM table.
            return clean_ref

        try:
            entity_uuid = uuid.UUID(clean_ref)
        except ValueError as exc:
            raise CaseValidationError(
                f"Invalid UUID reference_id '{clean_ref}' for evidence_type '{evidence_type}'."
            ) from exc

        entity = db.get(model, entity_uuid)
        if entity is None:
            raise CaseNotFoundError(
                f"Referenced {evidence_type} '{clean_ref}' does not exist."
            )
        if entity.customer_id != case.customer_id:
            raise CaseValidationError(
                f"Referenced {evidence_type} '{clean_ref}' does not belong to case customer."
            )
        return str(entity_uuid)

    def add_note(
        self,
        db: Session,
        *,
        case_id: uuid.UUID,
        actor: User,
        category: str,
        content: str,
    ) -> InvestigationNote:
        """Append a new immutable InvestigationNote and record a CaseActivity entry."""
        case = self._get_case_with_access(db, case_id, actor)
        if case.status == "CLOSED":
            raise InvalidCaseTransitionError("Cannot add investigation notes to a CLOSED case.")

        if category not in ALLOWED_NOTE_CATEGORIES:
            raise CaseValidationError(
                f"Invalid note category '{category}'. "
                f"Allowed values: {sorted(ALLOWED_NOTE_CATEGORIES)}."
            )

        clean_content = content.strip() if isinstance(content, str) else ""
        if not clean_content:
            raise CaseValidationError("Investigation note content cannot be empty.")

        note = InvestigationNote(
            id=uuid.uuid4(),
            case_id=case.id,
            author_id=actor.id,
            category=category,
            content=clean_content,
        )
        db.add(note)
        db.flush()

        activity = CaseActivity(
            case_id=case.id,
            actor_id=actor.id,
            activity_type="NOTE_ADDED",
            description=f"Added {category} investigation note.",
            details={"note_id": str(note.id), "category": category},
        )
        db.add(activity)
        db.flush()
        return note

    def list_notes(
        self,
        db: Session,
        *,
        case_id: uuid.UUID,
        actor: User,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[InvestigationNote], int]:
        """List append-only investigation notes for a case in chronological order."""
        case = self._get_case_with_access(db, case_id, actor)
        return self._list_case_records(db, InvestigationNote, case.id, limit, offset)

    def add_evidence(
        self,
        db: Session,
        *,
        case_id: uuid.UUID,
        actor: User,
        evidence_type: str,
        reference_id: str,
        summary: str,
    ) -> CaseEvidence:
        """Pin a validated forensic evidence reference to a case and record a CaseActivity entry."""
        case = self._get_case_with_access(db, case_id, actor)
        if case.status == "CLOSED":
            raise InvalidCaseTransitionError("Cannot link evidence to a CLOSED case.")

        validated_ref = self._validate_evidence_reference(
            db,
            case=case,
            evidence_type=evidence_type,
            reference_id=reference_id,
        )

        clean_summary = summary.strip() if isinstance(summary, str) else ""
        if not clean_summary:
            raise CaseValidationError("Evidence summary cannot be empty.")
        if len(clean_summary) > 300:
            raise CaseValidationError("Evidence summary must not exceed 300 characters.")

        evidence = CaseEvidence(
            id=uuid.uuid4(),
            case_id=case.id,
            added_by=actor.id,
            evidence_type=evidence_type,
            reference_id=validated_ref,
            summary=clean_summary,
        )
        db.add(evidence)
        db.flush()

        activity = CaseActivity(
            case_id=case.id,
            actor_id=actor.id,
            activity_type="EVIDENCE_LINKED",
            description=f"Linked {evidence_type} evidence ({validated_ref}).",
            details={
                "evidence_id": str(evidence.id),
                "evidence_type": evidence_type,
                "reference_id": validated_ref,
            },
        )
        db.add(activity)
        db.flush()
        return evidence

    def list_evidence(
        self,
        db: Session,
        *,
        case_id: uuid.UUID,
        actor: User,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[CaseEvidence], int]:
        """List pinned case evidence items in chronological order."""
        case = self._get_case_with_access(db, case_id, actor)
        return self._list_case_records(db, CaseEvidence, case.id, limit, offset)

    def get_timeline(
        self,
        db: Session,
        *,
        case_id: uuid.UUID,
        actor: User,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[CaseActivity], int]:
        """Retrieve the chronological append-only CaseActivity timeline for a case."""
        case = self._get_case_with_access(db, case_id, actor)
        return self._list_case_records(db, CaseActivity, case.id, limit, offset)
