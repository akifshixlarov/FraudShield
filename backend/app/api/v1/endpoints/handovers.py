"""Phase 6 Shift Handover API endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import require_analyst_or_admin
from app.db.session import get_db
from app.handovers import (
    HandoverNotFoundError,
    HandoverPermissionError,
    HandoverService,
    HandoverValidationError,
)
from app.handovers.schemas import HandoverCreateRequest, HandoverOut
from app.models.user import User
from app.schemas.common import PaginatedResponse

router = APIRouter(prefix="/handovers", tags=["Shift Handovers"])
settings = get_settings()


@router.post("", response_model=HandoverOut, status_code=status.HTTP_201_CREATED)
def create_handover(
    payload: HandoverCreateRequest,
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> HandoverOut:
    """Create an immutable shift handover record."""
    try:
        return HandoverService.create_handover(db, actor=current_user, payload=payload)
    except HandoverValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except HandoverPermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc


@router.get("", response_model=PaginatedResponse[HandoverOut])
def list_handovers(
    limit: int = Query(default=settings.default_page_size, ge=1, le=settings.max_page_size),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[HandoverOut]:
    """List shift handovers ordered newest first (scoped for non-admin analysts)."""
    items, total = HandoverService.list_handovers(
        db, actor=current_user, limit=limit, offset=offset
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{handover_id}", response_model=HandoverOut)
def get_handover(
    handover_id: uuid.UUID,
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> HandoverOut:
    """Retrieve a single shift handover record by ID."""
    try:
        return HandoverService.get_handover(db, handover_id, actor=current_user)
    except HandoverNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except HandoverPermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
