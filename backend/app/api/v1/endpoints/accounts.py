"""Account read-only endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import require_analyst_or_admin
from app.db.session import get_db
from app.models.account import Account
from app.models.user import User
from app.schemas.account import AccountOut
from app.schemas.common import PaginatedResponse

router = APIRouter(prefix="/accounts", tags=["Accounts"])
settings = get_settings()


@router.get("", response_model=PaginatedResponse[AccountOut])
def list_accounts(
    limit: int = Query(default=settings.default_page_size, ge=1, le=settings.max_page_size),
    offset: int = Query(default=0, ge=0),
    customer_id: uuid.UUID | None = Query(default=None),
    currency: str | None = Query(default=None),
    account_status: str | None = Query(default=None),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AccountOut]:
    """Return paginated bank accounts with optional customer, currency, and status filters."""
    conditions = []
    if customer_id is not None:
        conditions.append(Account.customer_id == customer_id)
    if currency is not None:
        conditions.append(Account.currency == currency)
    if account_status is not None:
        conditions.append(Account.account_status == account_status)

    count_stmt = select(func.count()).select_from(Account)
    data_stmt = select(Account)
    if conditions:
        count_stmt = count_stmt.where(*conditions)
        data_stmt = data_stmt.where(*conditions)

    total = db.scalar(count_stmt) or 0
    items = list(
        db.scalars(
            data_stmt.order_by(Account.created_at.asc(), Account.id.asc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{account_id}", response_model=AccountOut)
def get_account(
    account_id: uuid.UUID,
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> Account:
    """Return a single account by UUID."""
    account = db.get(Account, account_id)
    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account not found",
        )
    return account
