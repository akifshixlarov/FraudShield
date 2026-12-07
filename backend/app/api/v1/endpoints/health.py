"""Health check endpoint."""

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("")
def health_check(db: Session = Depends(get_db)) -> JSONResponse:
    """Return application and database connectivity status without exposing secrets."""
    settings = get_settings()
    db_status = "connected"
    http_status = status.HTTP_200_OK
    app_status = "healthy"

    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "disconnected"
        app_status = "degraded"
        http_status = status.HTTP_503_SERVICE_UNAVAILABLE

    return JSONResponse(
        status_code=http_status,
        content={
            "status": app_status,
            "database": db_status,
            "api_version": settings.app_version,
        },
    )
