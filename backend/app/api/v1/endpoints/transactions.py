"""Transaction read-only endpoints."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import require_analyst_or_admin
from app.db.session import get_db
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.transaction import TransactionOut

router = APIRouter(prefix="/transactions", tags=["Transactions"])
settings = get_settings()


@router.get("", response_model=PaginatedResponse[TransactionOut])
def list_transactions(
    limit: int = Query(default=settings.default_page_size, ge=1, le=settings.max_page_size),
    offset: int = Query(default=0, ge=0),
    customer_id: uuid.UUID | None = Query(default=None),
    account_id: uuid.UUID | None = Query(default=None),
    transaction_status: str | None = Query(default=None),
    transaction_type: str | None = Query(default=None),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[TransactionOut]:
    """Return paginated transactions sorted newest-first with deterministic tie-breaking."""
    conditions = []
    if customer_id is not None:
        conditions.append(Transaction.customer_id == customer_id)
    if account_id is not None:
        conditions.append(Transaction.account_id == account_id)
    if transaction_status is not None:
        conditions.append(Transaction.transaction_status == transaction_status)
    if transaction_type is not None:
        conditions.append(Transaction.transaction_type == transaction_type)
    if start_date is not None:
        conditions.append(Transaction.transaction_timestamp >= start_date)
    if end_date is not None:
        conditions.append(Transaction.transaction_timestamp <= end_date)

    count_stmt = select(func.count()).select_from(Transaction)
    data_stmt = select(Transaction)
    if conditions:
        count_stmt = count_stmt.where(*conditions)
        data_stmt = data_stmt.where(*conditions)

    total = db.scalar(count_stmt) or 0
    items = list(
        db.scalars(
            data_stmt.order_by(Transaction.transaction_timestamp.desc(), Transaction.id.asc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{transaction_id}", response_model=TransactionOut)
def get_transaction(
    transaction_id: uuid.UUID,
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> Transaction:
    """Return a single transaction by UUID."""
    transaction = db.get(Transaction, transaction_id)
    if transaction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found",
        )
    return transaction
