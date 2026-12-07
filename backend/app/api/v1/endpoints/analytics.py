"""Phase 6 Fraud Analytics API endpoints."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.analytics.schemas import (
    AtoAnalyticsOut,
    FalsePositiveAnalyticsOut,
    FraudAnalyticsOut,
    RiskAnalyticsOut,
    RuleEffectivenessOut,
)
from app.analytics.service import AnalyticsService
from app.core.permissions import require_analyst_or_admin
from app.db.session import get_db
from app.models.user import User

router = APIRouter(prefix="/analytics", tags=["Analytics"])

_MAX_DATE_RANGE_DAYS = 366


def _normalize_utc(dt: datetime) -> datetime:
    """Normalize a datetime to UTC, treating naive datetimes as UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def validate_date_range(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
) -> tuple[datetime | None, datetime | None]:
    """Validate optional start_date/end_date query parameters."""
    if start_date is not None and end_date is not None:
        start_utc = _normalize_utc(start_date)
        end_utc = _normalize_utc(end_date)
        if start_utc > end_utc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="start_date must be less than or equal to end_date.",
            )
        if (end_utc - start_utc) > timedelta(days=_MAX_DATE_RANGE_DAYS):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Date range cannot exceed {_MAX_DATE_RANGE_DAYS} days.",
            )
    return start_date, end_date


@router.get("/fraud", response_model=FraudAnalyticsOut)
def get_fraud_analytics(
    date_range: tuple[datetime | None, datetime | None] = Depends(validate_date_range),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> FraudAnalyticsOut:
    """Return transaction fraud metrics, status breakdown, and alert time-series."""
    start_date, end_date = date_range
    return AnalyticsService.get_fraud_analytics(db, start_date=start_date, end_date=end_date)


@router.get("/ato", response_model=AtoAnalyticsOut)
def get_ato_analytics(
    date_range: tuple[datetime | None, datetime | None] = Depends(validate_date_range),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> AtoAnalyticsOut:
    """Return account takeover (ATO) login, device, security event, and alert trends."""
    start_date, end_date = date_range
    return AnalyticsService.get_ato_analytics(db, start_date=start_date, end_date=end_date)


@router.get("/risk", response_model=RiskAnalyticsOut)
def get_risk_analytics(
    date_range: tuple[datetime | None, datetime | None] = Depends(validate_date_range),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> RiskAnalyticsOut:
    """Return risk level counts, score distribution, daily trends, and outcome cross-tab."""
    start_date, end_date = date_range
    return AnalyticsService.get_risk_analytics(db, start_date=start_date, end_date=end_date)


@router.get("/false-positives", response_model=FalsePositiveAnalyticsOut)
def get_false_positive_analytics(
    date_range: tuple[datetime | None, datetime | None] = Depends(validate_date_range),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> FalsePositiveAnalyticsOut:
    """Return false positive rate analytics derived from resolved FALSE_POSITIVE cases."""
    start_date, end_date = date_range
    return AnalyticsService.get_false_positive_analytics(
        db, start_date=start_date, end_date=end_date
    )


@router.get("/rules", response_model=RuleEffectivenessOut)
def get_rule_effectiveness(
    date_range: tuple[datetime | None, datetime | None] = Depends(validate_date_range),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> RuleEffectivenessOut:
    """Return effectiveness metrics across all configured fraud rules."""
    start_date, end_date = date_range
    return AnalyticsService.get_rule_effectiveness(db, start_date=start_date, end_date=end_date)
