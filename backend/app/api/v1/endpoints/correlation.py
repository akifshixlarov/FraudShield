"""Phase 3 multi-event correlation evaluation and history endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import require_analyst_or_admin
from app.correlation.engine import EventCorrelationEngine
from app.db.session import get_db
from app.detection.base import InvalidRuleConfigError
from app.detection.engine import (
    DetectionService,
    ResourceNotFoundError,
    UnsupportedRuleTargetError,
)
from app.models.correlation_result import CorrelationResult
from app.models.customer import Customer
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.correlation import (
    CorrelationEvaluateRequest,
    CorrelationEvaluateResponse,
    CorrelationResultOut,
)

router = APIRouter(prefix="/correlation", tags=["Correlation"])
settings = get_settings()

detection_service = DetectionService()
correlation_engine = EventCorrelationEngine()


@router.post("/customers/{customer_id}/evaluate", response_model=CorrelationEvaluateResponse)
def evaluate_customer_correlation(
    customer_id: uuid.UUID,
    payload: CorrelationEvaluateRequest | None = Body(default=None),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> CorrelationEvaluateResponse:
    """Evaluate all registered correlation patterns for a customer and persist matches."""
    request = payload or CorrelationEvaluateRequest()

    try:
        tx_results = detection_service.evaluate_customer_transactions(
            db,
            customer_id=customer_id,
        )
        ato_results = detection_service.evaluate_customer_security(
            db,
            customer_id=customer_id,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (InvalidRuleConfigError, UnsupportedRuleTargetError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    results = correlation_engine.evaluate_customer(
        db,
        customer_id=customer_id,
        detection_results=[*tx_results, *ato_results],
        window_minutes=request.window_minutes,
        persist=True,
    )
    db.commit()

    return CorrelationEvaluateResponse(
        customer_id=customer_id,
        evaluated_patterns=len(results),
        matched_count=sum(1 for item in results if item.matched),
        results=results,
    )


@router.get("/customers/{customer_id}", response_model=PaginatedResponse[CorrelationResultOut])
def list_customer_correlations(
    customer_id: uuid.UUID,
    limit: int = Query(default=settings.default_page_size, ge=1, le=settings.max_page_size),
    offset: int = Query(default=0, ge=0),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[CorrelationResultOut]:
    """Return paginated persisted correlation results for a customer."""
    if db.get(Customer, customer_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Customer {customer_id} was not found.",
        )

    total = (
        db.scalar(
            select(func.count())
            .select_from(CorrelationResult)
            .where(CorrelationResult.customer_id == customer_id)
        )
        or 0
    )
    rows = list(
        db.scalars(
            select(CorrelationResult)
            .where(CorrelationResult.customer_id == customer_id)
            .order_by(
                CorrelationResult.correlation_timestamp.desc(),
                CorrelationResult.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return PaginatedResponse[CorrelationResultOut](
        items=[CorrelationResultOut.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )
