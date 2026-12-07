"""Phase 6 Automated Reporting and Export API endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.permissions import require_analyst_or_admin
from app.db.session import get_db
from app.models.user import User
from app.reporting.schemas import ReportPeriod, ReportSummaryOut
from app.reporting.service import ReportingService, ReportValidationError

router = APIRouter(prefix="/reports", tags=["Reports"])


def _generate_report_or_422(
    db: Session,
    *,
    period: ReportPeriod,
    start_date: datetime | None,
    end_date: datetime | None,
    actor: User,
) -> ReportSummaryOut:
    """Generate a report and map ReportValidationError to HTTP 422."""
    try:
        return ReportingService.generate_report(
            db,
            period=period,
            start_date=start_date,
            end_date=end_date,
            actor=actor,
        )
    except ReportValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.get("", response_model=ReportSummaryOut)
def get_report_summary(
    period: ReportPeriod = Query(default="DAILY"),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> ReportSummaryOut:
    """Generate a structured fraud, ATO, risk, rule, and operational summary report."""
    return _generate_report_or_422(
        db,
        period=period,
        start_date=start_date,
        end_date=end_date,
        actor=current_user,
    )


@router.get("/export")
def export_report(
    period: ReportPeriod = Query(default="DAILY"),
    format: Literal["csv", "pdf"] = Query(default="csv"),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    current_user: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> Response:
    """Export a FraudShield summary report as a downloadable CSV or PDF attachment."""
    report = _generate_report_or_422(
        db,
        period=period,
        start_date=start_date,
        end_date=end_date,
        actor=current_user,
    )
    date_stamp = report.end_date.astimezone(timezone.utc).strftime("%Y%m%d")
    filename = f"fraudshield_report_{period.lower()}_{date_stamp}.{format}"

    if format == "csv":
        content = ReportingService.export_csv(report)
        media_type = "text/csv; charset=utf-8"
    else:
        content = ReportingService.export_pdf(report)
        media_type = "application/pdf"

    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
