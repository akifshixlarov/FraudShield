"""Device read-only endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import require_analyst_or_admin
from app.db.session import get_db
from app.models.device import Device
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.device import DeviceOut

router = APIRouter(prefix="/devices", tags=["Devices"])
settings = get_settings()


@router.get("", response_model=PaginatedResponse[DeviceOut])
def list_devices(
    limit: int = Query(default=settings.default_page_size, ge=1, le=settings.max_page_size),
    offset: int = Query(default=0, ge=0),
    customer_id: uuid.UUID | None = Query(default=None),
    is_trusted: bool | None = Query(default=None),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DeviceOut]:
    """Return paginated customer devices with optional customer and trust filters."""
    conditions = []
    if customer_id is not None:
        conditions.append(Device.customer_id == customer_id)
    if is_trusted is not None:
        conditions.append(Device.is_trusted == is_trusted)

    count_stmt = select(func.count()).select_from(Device)
    data_stmt = select(Device)
    if conditions:
        count_stmt = count_stmt.where(*conditions)
        data_stmt = data_stmt.where(*conditions)

    total = db.scalar(count_stmt) or 0
    items = list(
        db.scalars(
            data_stmt.order_by(Device.created_at.asc(), Device.id.asc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{device_id}", response_model=DeviceOut)
def get_device(
    device_id: uuid.UUID,
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> Device:
    """Return a single device by UUID."""
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Device not found",
        )
    return device
