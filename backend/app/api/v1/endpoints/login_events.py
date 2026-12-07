"""Login event telemetry read-only endpoints."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import require_analyst_or_admin
from app.db.session import get_db
from app.models.login_event import LoginEvent
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.login_event import LoginEventOut

router = APIRouter(prefix="/login-events", tags=["Login Events"])
settings = get_settings()


@router.get("", response_model=PaginatedResponse[LoginEventOut])
def list_login_events(
    limit: int = Query(default=settings.default_page_size, ge=1, le=settings.max_page_size),
    offset: int = Query(default=0, ge=0),
    customer_id: uuid.UUID | None = Query(default=None),
    authentication_status: str | None = Query(default=None),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[LoginEventOut]:
    """Return paginated login events sorted newest-first with deterministic tie-breaking."""
    conditions = []
    if customer_id is not None:
        conditions.append(LoginEvent.customer_id == customer_id)
    if authentication_status is not None:
        conditions.append(LoginEvent.authentication_status == authentication_status)
    if start_date is not None:
        conditions.append(LoginEvent.event_timestamp >= start_date)
    if end_date is not None:
        conditions.append(LoginEvent.event_timestamp <= end_date)

    count_stmt = select(func.count()).select_from(LoginEvent)
    data_stmt = select(LoginEvent)
    if conditions:
        count_stmt = count_stmt.where(*conditions)
        data_stmt = data_stmt.where(*conditions)

    total = db.scalar(count_stmt) or 0
    items = list(
        db.scalars(
            data_stmt.order_by(LoginEvent.event_timestamp.desc(), LoginEvent.id.asc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{event_id}", response_model=LoginEventOut)
def get_login_event(
    event_id: uuid.UUID,
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> LoginEvent:
    """Return a single login event by UUID."""
    event = db.get(LoginEvent, event_id)
    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Login event not found",
        )
    return event
