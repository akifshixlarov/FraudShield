"""Phase 4 fraud case management, investigation, and customer verification endpoints."""

from __future__ import annotations

import uuid
from typing import Any, NoReturn, TypeVar

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.cases import (
    CaseNotFoundError,
    CasePermissionError,
    CaseValidationError,
    DuplicateCaseForAlertError,
    InvalidCaseTransitionError,
    InvalidVerificationStateError,
    VerificationNotFoundError,
)
from app.cases.case_service import CaseService
from app.cases.investigation_service import InvestigationService
from app.cases.verification_service import VerificationService
from app.core.config import get_settings
from app.core.permissions import require_analyst_or_admin
from app.db.session import get_db
from app.models.user import User
from app.schemas.case import (
    CaseActivityOut,
    CaseAssignRequest,
    CaseCreateRequest,
    CaseOut,
    CasePriority,
    CaseResolveRequest,
    CaseStatus,
    CaseStatusRequest,
    CaseUpdateRequest,
    EvidenceCreateRequest,
    EvidenceOut,
    NoteCreateRequest,
    NoteOut,
    VerificationCompleteRequest,
    VerificationInitiateRequest,
    VerificationOut,
)
from app.schemas.common import PaginatedResponse

router = APIRouter(prefix="/cases", tags=["Cases"])
settings = get_settings()

case_service = CaseService()
investigation_service = InvestigationService()
verification_service = VerificationService()

SchemaT = TypeVar("SchemaT", bound=BaseModel)

_DOMAIN_ERROR_STATUS: tuple[tuple[tuple[type[Exception], ...], int], ...] = (
    ((CasePermissionError,), status.HTTP_403_FORBIDDEN),
    ((CaseNotFoundError, VerificationNotFoundError), status.HTTP_404_NOT_FOUND),
    (
        (
            DuplicateCaseForAlertError,
            InvalidCaseTransitionError,
            InvalidVerificationStateError,
        ),
        status.HTTP_409_CONFLICT,
    ),
    ((CaseValidationError,), status.HTTP_422_UNPROCESSABLE_ENTITY),
)

_HANDLED_CASE_ERRORS = (
    CasePermissionError,
    CaseNotFoundError,
    VerificationNotFoundError,
    DuplicateCaseForAlertError,
    InvalidCaseTransitionError,
    InvalidVerificationStateError,
    CaseValidationError,
)


def _raise_case_http_error(exc: Exception) -> NoReturn:
    """Translate Phase 4 domain exceptions into appropriate HTTP status responses."""
    for exc_types, http_status in _DOMAIN_ERROR_STATUS:
        if isinstance(exc, exc_types):
            raise HTTPException(status_code=http_status, detail=str(exc)) from exc
    raise exc


def _build_paginated(
    rows: list[Any],
    total: int,
    limit: int,
    offset: int,
    schema_cls: type[SchemaT],
) -> PaginatedResponse[SchemaT]:
    """Serialize ORM rows into a standardized PaginatedResponse."""
    return PaginatedResponse[schema_cls](
        items=[schema_cls.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=CaseOut, status_code=status.HTTP_201_CREATED)
def create_case(
    payload: CaseCreateRequest,
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> CaseOut:
    """Create a new fraud investigation case from an existing fraud alert."""
    try:
        case = case_service.create_case_from_alert(
            db,
            alert_id=payload.alert_id,
            actor=current_user,
            title=payload.title,
            description=payload.description,
            priority=payload.priority,
            assigned_analyst_id=payload.assigned_analyst_id,
        )
    except _HANDLED_CASE_ERRORS as exc:
        _raise_case_http_error(exc)

    db.commit()
    db.refresh(case)
    return CaseOut.model_validate(case)


@router.get("", response_model=PaginatedResponse[CaseOut])
def list_cases(
    case_status: CaseStatus | None = Query(default=None, alias="status"),
    priority: CasePriority | None = Query(default=None),
    customer_id: uuid.UUID | None = Query(default=None),
    assigned_analyst_id: uuid.UUID | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=settings.default_page_size, ge=1, le=settings.max_page_size),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[CaseOut]:
    """List fraud cases visible to the caller with optional filters and pagination."""
    rows, total = case_service.list_cases(
        db,
        actor=current_user,
        status=case_status,
        priority=priority,
        customer_id=customer_id,
        assigned_analyst_id=assigned_analyst_id,
        search=search,
        limit=limit,
        offset=offset,
    )
    return _build_paginated(rows, total, limit, offset, CaseOut)


@router.get("/{case_id}", response_model=CaseOut)
def get_case(
    case_id: uuid.UUID,
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> CaseOut:
    """Retrieve a single fraud case by ID with case-level ownership enforcement."""
    try:
        case = case_service.get_case(db, case_id=case_id, actor=current_user)
    except _HANDLED_CASE_ERRORS as exc:
        _raise_case_http_error(exc)
    return CaseOut.model_validate(case)


@router.patch("/{case_id}", response_model=CaseOut)
def update_case(
    case_id: uuid.UUID,
    payload: CaseUpdateRequest,
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> CaseOut:
    """Update editable fields (title, description, priority) on an active fraud case."""
    try:
        case = case_service.update_case(
            db,
            case_id=case_id,
            actor=current_user,
            title=payload.title,
            description=payload.description,
            priority=payload.priority,
        )
    except _HANDLED_CASE_ERRORS as exc:
        _raise_case_http_error(exc)

    db.commit()
    db.refresh(case)
    return CaseOut.model_validate(case)


@router.post("/{case_id}/assign", response_model=CaseOut)
def assign_case(
    case_id: uuid.UUID,
    payload: CaseAssignRequest,
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> CaseOut:
    """Assign or reassign a fraud case to an active analyst."""
    try:
        case = case_service.assign_case(
            db,
            case_id=case_id,
            actor=current_user,
            assigned_analyst_id=payload.assigned_analyst_id,
            reason=payload.reason,
        )
    except _HANDLED_CASE_ERRORS as exc:
        _raise_case_http_error(exc)

    db.commit()
    db.refresh(case)
    return CaseOut.model_validate(case)


@router.post("/{case_id}/status", response_model=CaseOut)
def transition_case_status(
    case_id: uuid.UUID,
    payload: CaseStatusRequest,
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> CaseOut:
    """Transition a fraud case along the allowed status lifecycle."""
    try:
        case = case_service.transition_status(
            db,
            case_id=case_id,
            actor=current_user,
            new_status=payload.status,
            reason=payload.reason,
        )
    except _HANDLED_CASE_ERRORS as exc:
        _raise_case_http_error(exc)

    db.commit()
    db.refresh(case)
    return CaseOut.model_validate(case)


@router.post("/{case_id}/resolve", response_model=CaseOut)
def resolve_case(
    case_id: uuid.UUID,
    payload: CaseResolveRequest,
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> CaseOut:
    """Resolve a fraud case with a structured outcome and explanation."""
    try:
        case = case_service.resolve_case(
            db,
            case_id=case_id,
            actor=current_user,
            resolution_outcome=payload.resolution_outcome,
            resolution_explanation=payload.resolution_explanation,
            close_immediately=payload.close_immediately,
        )
    except _HANDLED_CASE_ERRORS as exc:
        _raise_case_http_error(exc)

    db.commit()
    db.refresh(case)
    return CaseOut.model_validate(case)


@router.post("/{case_id}/notes", response_model=NoteOut, status_code=status.HTTP_201_CREATED)
def add_case_note(
    case_id: uuid.UUID,
    payload: NoteCreateRequest,
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> NoteOut:
    """Append an immutable categorized investigation note to a fraud case."""
    try:
        note = investigation_service.add_note(
            db,
            case_id=case_id,
            actor=current_user,
            category=payload.category,
            content=payload.content,
        )
    except _HANDLED_CASE_ERRORS as exc:
        _raise_case_http_error(exc)

    db.commit()
    db.refresh(note)
    return NoteOut.model_validate(note)


@router.get("/{case_id}/notes", response_model=PaginatedResponse[NoteOut])
def list_case_notes(
    case_id: uuid.UUID,
    limit: int = Query(default=settings.default_page_size, ge=1, le=settings.max_page_size),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[NoteOut]:
    """List append-only investigation notes for a case in chronological order."""
    try:
        rows, total = investigation_service.list_notes(
            db,
            case_id=case_id,
            actor=current_user,
            limit=limit,
            offset=offset,
        )
    except _HANDLED_CASE_ERRORS as exc:
        _raise_case_http_error(exc)
    return _build_paginated(rows, total, limit, offset, NoteOut)


@router.post(
    "/{case_id}/evidence",
    response_model=EvidenceOut,
    status_code=status.HTTP_201_CREATED,
)
def add_case_evidence(
    case_id: uuid.UUID,
    payload: EvidenceCreateRequest,
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> EvidenceOut:
    """Pin a validated forensic evidence reference to a fraud case."""
    try:
        evidence = investigation_service.add_evidence(
            db,
            case_id=case_id,
            actor=current_user,
            evidence_type=payload.evidence_type,
            reference_id=payload.reference_id,
            summary=payload.summary,
        )
    except _HANDLED_CASE_ERRORS as exc:
        _raise_case_http_error(exc)

    db.commit()
    db.refresh(evidence)
    return EvidenceOut.model_validate(evidence)


@router.get("/{case_id}/evidence", response_model=PaginatedResponse[EvidenceOut])
def list_case_evidence(
    case_id: uuid.UUID,
    limit: int = Query(default=settings.default_page_size, ge=1, le=settings.max_page_size),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[EvidenceOut]:
    """List pinned forensic evidence items for a case in chronological order."""
    try:
        rows, total = investigation_service.list_evidence(
            db,
            case_id=case_id,
            actor=current_user,
            limit=limit,
            offset=offset,
        )
    except _HANDLED_CASE_ERRORS as exc:
        _raise_case_http_error(exc)
    return _build_paginated(rows, total, limit, offset, EvidenceOut)


@router.get("/{case_id}/timeline", response_model=PaginatedResponse[CaseActivityOut])
def get_case_timeline(
    case_id: uuid.UUID,
    limit: int = Query(default=settings.default_page_size, ge=1, le=settings.max_page_size),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[CaseActivityOut]:
    """Retrieve the chronological append-only activity timeline for a case."""
    try:
        rows, total = investigation_service.get_timeline(
            db,
            case_id=case_id,
            actor=current_user,
            limit=limit,
            offset=offset,
        )
    except _HANDLED_CASE_ERRORS as exc:
        _raise_case_http_error(exc)
    return _build_paginated(rows, total, limit, offset, CaseActivityOut)


@router.post(
    "/{case_id}/verifications",
    response_model=VerificationOut,
    status_code=status.HTTP_201_CREATED,
)
def initiate_case_verification(
    case_id: uuid.UUID,
    payload: VerificationInitiateRequest,
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> VerificationOut:
    """Initiate a simulated customer verification attempt for a fraud case."""
    try:
        verification = verification_service.initiate_verification(
            db,
            case_id=case_id,
            actor=current_user,
            verification_method=payload.verification_method,
            analyst_notes=payload.analyst_notes,
        )
    except _HANDLED_CASE_ERRORS as exc:
        _raise_case_http_error(exc)

    db.commit()
    db.refresh(verification)
    return VerificationOut.model_validate(verification)


@router.get("/{case_id}/verifications", response_model=PaginatedResponse[VerificationOut])
def list_case_verifications(
    case_id: uuid.UUID,
    limit: int = Query(default=settings.default_page_size, ge=1, le=settings.max_page_size),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[VerificationOut]:
    """List simulated customer verifications for a case in chronological order."""
    try:
        rows, total = verification_service.list_verifications(
            db,
            case_id=case_id,
            actor=current_user,
            limit=limit,
            offset=offset,
        )
    except _HANDLED_CASE_ERRORS as exc:
        _raise_case_http_error(exc)
    return _build_paginated(rows, total, limit, offset, VerificationOut)


@router.post(
    "/{case_id}/verifications/{verification_id}/complete",
    response_model=VerificationOut,
)
def complete_case_verification(
    case_id: uuid.UUID,
    verification_id: uuid.UUID,
    payload: VerificationCompleteRequest,
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> VerificationOut:
    """Complete a pending simulated customer verification and optionally transition case status."""
    try:
        verification = verification_service.complete_verification(
            db,
            case_id=case_id,
            verification_id=verification_id,
            actor=current_user,
            outcome=payload.outcome,
            analyst_notes=payload.analyst_notes,
            update_case_status=payload.update_case_status,
        )
    except _HANDLED_CASE_ERRORS as exc:
        _raise_case_http_error(exc)

    db.commit()
    db.refresh(verification)
    return VerificationOut.model_validate(verification)
