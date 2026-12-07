"""Phase 6 Operational Performance Metrics API endpoint."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1.endpoints.analytics import validate_date_range
from app.core.permissions import require_analyst_or_admin
from app.db.session import get_db
from app.models.user import User
from app.operations.schemas import OperationalMetricsOut
from app.operations.service import OperationalMetricsService

router = APIRouter(prefix="/operations", tags=["Operations"])


@router.get("/metrics", response_model=OperationalMetricsOut)
def get_operational_metrics(
    date_range: tuple[datetime | None, datetime | None] = Depends(validate_date_range),
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> OperationalMetricsOut:
    """Return operational SLA, alert/case backlog, and analyst workload metrics."""
    start_date, end_date = date_range
    return OperationalMetricsService.get_metrics(
        db,
        start_date=start_date,
        end_date=end_date,
        actor=current_user,
    )
