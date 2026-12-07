"""Phase 3 fraud alert listing, inspection, and triage lifecycle endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.alerts.service import (
    AlertNotFoundError,
    AlertService,
    InvalidAlertTransitionError,
)
from app.core.config import get_settings
from app.core.permissions import require_analyst_or_admin
from app.db.session import get_db
from app.models.user import User
from app.schemas.alert import AlertOut, AlertResolveRequest
from app.schemas.common import PaginatedResponse

router = APIRouter(prefix="/alerts", tags=["Alerts"])
settings = get_settings()
alert_service = AlertService()


@router.get("", response_model=PaginatedResponse[AlertOut])
def list_alerts(
    alert_status: Literal["NEW", "ACKNOWLEDGED", "RESOLVED"] | None = Query(
        default=None, alias="status"
    ),
    risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] | None = Query(default=None),
    priority: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] | None = Query(default=None),
    customer_id: uuid.UUID | None = Query(default=None),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    limit: int = Query(default=settings.default_page_size, ge=1, le=settings.max_page_size),
    offset: int = Query(default=0, ge=0),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AlertOut]:
    """List fraud alerts with optional filters and deterministic pagination."""
    rows, total = alert_service.list_alerts(
        db,
        status=alert_status,
        risk_level=risk_level,
        priority=priority,
        customer_id=customer_id,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse[AlertOut](
        items=[AlertOut.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{alert_id}", response_model=AlertOut)
def get_alert(
    alert_id: uuid.UUID,
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> AlertOut:
    """Retrieve a single fraud alert by ID."""
    try:
        alert = alert_service.get_alert(db, alert_id)
    except AlertNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return AlertOut.model_validate(alert)


@router.post("/{alert_id}/acknowledge", response_model=AlertOut)
def acknowledge_alert(
    alert_id: uuid.UUID,
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> AlertOut:
    """Acknowledge a NEW fraud alert."""
    try:
        alert = alert_service.acknowledge_alert(
            db,
            alert_id=alert_id,
            actor_user_id=current_user.id,
        )
    except AlertNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidAlertTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    db.commit()
    db.refresh(alert)
    return AlertOut.model_validate(alert)


@router.post("/{alert_id}/resolve", response_model=AlertOut)
def resolve_alert(
    alert_id: uuid.UUID,
    payload: AlertResolveRequest | None = Body(default=None),
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> AlertOut:
    """Resolve an ACKNOWLEDGED fraud alert with an optional resolution note."""
    try:
        alert = alert_service.resolve_alert(
            db,
            alert_id=alert_id,
            actor_user_id=current_user.id,
            resolution_note=payload.resolution_note if payload is not None else None,
        )
    except AlertNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidAlertTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    db.commit()
    db.refresh(alert)
    return AlertOut.model_validate(alert)
