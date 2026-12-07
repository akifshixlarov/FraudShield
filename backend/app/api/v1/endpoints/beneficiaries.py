"""Beneficiary read-only endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import require_analyst_or_admin
from app.db.session import get_db
from app.models.beneficiary import Beneficiary
from app.models.user import User
from app.schemas.beneficiary import BeneficiaryOut
from app.schemas.common import PaginatedResponse

router = APIRouter(prefix="/beneficiaries", tags=["Beneficiaries"])
settings = get_settings()


@router.get("", response_model=PaginatedResponse[BeneficiaryOut])
def list_beneficiaries(
    limit: int = Query(default=settings.default_page_size, ge=1, le=settings.max_page_size),
    offset: int = Query(default=0, ge=0),
    customer_id: uuid.UUID | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[BeneficiaryOut]:
    """Return paginated beneficiaries with optional customer and active status filters."""
    conditions = []
    if customer_id is not None:
        conditions.append(Beneficiary.customer_id == customer_id)
    if is_active is not None:
        conditions.append(Beneficiary.is_active == is_active)

    count_stmt = select(func.count()).select_from(Beneficiary)
    data_stmt = select(Beneficiary)
    if conditions:
        count_stmt = count_stmt.where(*conditions)
        data_stmt = data_stmt.where(*conditions)

    total = db.scalar(count_stmt) or 0
    items = list(
        db.scalars(
            data_stmt.order_by(Beneficiary.created_at.asc(), Beneficiary.id.asc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{beneficiary_id}", response_model=BeneficiaryOut)
def get_beneficiary(
    beneficiary_id: uuid.UUID,
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> Beneficiary:
    """Return a single beneficiary by UUID."""
    beneficiary = db.get(Beneficiary, beneficiary_id)
    if beneficiary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Beneficiary not found",
        )
    return beneficiary
